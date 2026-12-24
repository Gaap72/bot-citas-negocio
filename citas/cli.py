# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Punto de entrada de línea de comandos para ejecutar o comprobar el bot."""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path

from citas.agenda import calcular_huecos_libres, formatear_fecha_larga
from citas.almacen import AlmacenCitas
from citas.bot import BotCitas
from citas.config import ConfigNegocio, ErrorConfiguracion, cargar_configuracion
from citas.recordatorios import ServicioRecordatorios
from citas.telegram import ClienteTelegramHTTP, ErrorTelegram, FiltroEnmascararToken

logger = logging.getLogger(__name__)


class _SenalApagado(BaseException):
    """Excepción interna para interrumpir el polling de inmediato ante SIGTERM."""


def cargar_archivo_env(ruta: Path) -> None:
    """Carga pares CLAVE=VALOR desde un archivo .env sin sobrescribir variables existentes."""
    if not ruta.is_file():
        return
    try:
        lineas = ruta.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for linea in lineas:
        limpia = linea.strip()
        if not limpia or limpia.startswith("#") or "=" not in limpia:
            continue
        clave, valor = limpia.split("=", 1)
        clave = clave.strip()
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in {"'", '"'}:
            valor = valor[1:-1]
        if clave and clave not in os.environ:
            os.environ[clave] = valor


def configurar_logging(nivel_texto: str, token: str = "") -> None:
    """Configura el logging raíz con filtrado obligatorio del token de Telegram."""
    nivel = getattr(logging, nivel_texto.upper(), logging.INFO)
    logging.basicConfig(
        level=nivel,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    filtro = FiltroEnmascararToken(token)
    raiz = logging.getLogger()
    raiz.addFilter(filtro)
    for handler in raiz.handlers:
        handler.addFilter(filtro)


def construir_resumen_comprobacion(
    config: ConfigNegocio, ahora: datetime | None = None
) -> str:
    """Construye un reporte de texto con los datos del negocio y huecos de hoy y mañana."""
    instante = ahora.astimezone(config.zona_horaria) if ahora else datetime.now(config.zona_horaria)
    hoy = instante.date()
    manana = hoy + timedelta(days=1)

    lineas = [
        f"Configuración válida: {config.nombre}",
        f"Dirección: {config.direccion}",
        f"Desfase UTC: {config.desfase_utc}",
        f"Servicios configurados: {len(config.servicios)}",
        f"Intervalo de huecos: {config.intervalo_huecos_min} min | "
        f"Antelación mínima: {config.antelacion_minima_min} min | "
        f"Cancelación mínima: {config.horas_minimas_cancelacion} h",
    ]

    for etiqueta, fecha in (("Hoy", hoy), ("Mañana", manana)):
        lineas.append(f"\n{etiqueta} ({formatear_fecha_larga(fecha)}):")
        for servicio in config.servicios:
            huecos = calcular_huecos_libres(
                config=config,
                servicio=servicio,
                fecha=fecha,
                citas_existentes=(),
                bloqueos=(),
                ahora=instante,
            )
            detalle = (
                f"  - {servicio.nombre} ({servicio.duracion_min} min, "
                f"${servicio.precio_mxn} MXN):"
            )
            if huecos:
                horas = ", ".join(h.inicio.strftime("%H:%M") for h in huecos)
                lineas.append(f"{detalle} {len(huecos)} huecos -> {horas}")
            else:
                lineas.append(f"{detalle} sin huecos disponibles")
    return "\n".join(lineas)


def _crear_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bot-citas",
        description="Bot de Telegram para gestión de citas en negocios locales.",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Ruta al archivo JSON del negocio (por defecto CITAS_CONFIG o negocio.ejemplo.json).",
    )
    parser.add_argument(
        "--db",
        default=None,
        help="Ruta al archivo SQLite (por defecto CITAS_DB o citas.db).",
    )
    parser.add_argument(
        "--comprobar",
        action="store_true",
        help=(
            "Valida la configuración y muestra los huecos de hoy y mañana "
            "sin conectarse a Telegram."
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Función principal de la CLI."""
    cargar_archivo_env(Path(".env"))
    parser = _crear_parser()
    args = parser.parse_args(argv)

    ruta_config = args.config or os.environ.get("CITAS_CONFIG") or "negocio.ejemplo.json"
    ruta_db = args.db or os.environ.get("CITAS_DB") or "citas.db"
    nivel_log = os.environ.get("LOG_LEVEL", "INFO")

    try:
        config = cargar_configuracion(ruta_config)
    except ErrorConfiguracion as exc:
        print(f"Error de configuración: {exc}", file=sys.stderr)
        return 1

    if args.comprobar:
        print(construir_resumen_comprobacion(config))
        return 0

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print(
            "Error: falta la variable de entorno TELEGRAM_BOT_TOKEN. "
            "Configúrala antes de iniciar el bot o usa --comprobar para validar la agenda.",
            file=sys.stderr,
        )
        return 1

    configurar_logging(nivel_log, token=token)

    admin_raw = os.environ.get("ADMIN_CHAT_ID", "").strip()
    admin_chat_id: int | None = None
    if admin_raw:
        try:
            admin_chat_id = int(admin_raw)
        except ValueError:
            print(
                f"Error: ADMIN_CHAT_ID debe ser un número entero, se recibió {admin_raw!r}.",
                file=sys.stderr,
            )
            return 1
    else:
        logger.info("ADMIN_CHAT_ID no configurado: comandos de dueño desactivados.")

    evento_parada = threading.Event()
    handler_sigterm_previo = None
    tiene_sigterm = hasattr(signal, "SIGTERM")

    def _manejar_sigterm(_signum: int, _frame: object) -> None:
        if not evento_parada.is_set():
            logger.info("Señal de apagado (SIGTERM) recibida. Cerrando el bot...")
            evento_parada.set()
            raise _SenalApagado()

    # Dejamos SIGINT con el comportamiento por defecto (KeyboardInterrupt) para que
    # Ctrl+C interrumpa de inmediato la espera del long polling.
    if tiene_sigterm:
        handler_sigterm_previo = signal.getsignal(signal.SIGTERM)
        signal.signal(signal.SIGTERM, _manejar_sigterm)

    codigo_salida = 0
    error_autenticacion = False
    telegram = ClienteTelegramHTTP(token)
    try:
        with AlmacenCitas(ruta_db, config.zona_horaria) as almacen:
            bot = BotCitas(config, almacen, telegram, admin_chat_id=admin_chat_id)
            recordatorios = ServicioRecordatorios(config, almacen, telegram)
            hilo_recordatorios = threading.Thread(
                target=recordatorios.ejecutar_bucle,
                args=(evento_parada, 60.0),
                name="recordatorios",
                daemon=True,
            )
            hilo_recordatorios.start()

            logger.info("Bot iniciado para '%s'. Esperando mensajes...", config.nombre)
            offset: int | None = None
            try:
                while not evento_parada.is_set():
                    try:
                        offset = bot.procesar_lote(offset=offset, timeout=25)
                    except ErrorTelegram as exc:
                        if exc.codigo_http in (401, 404):
                            detalle = (
                                f"Token de Telegram inválido o bot no encontrado "
                                f"(HTTP {exc.codigo_http}). Verifica TELEGRAM_BOT_TOKEN."
                            )
                            logger.error("%s", detalle)
                            print(f"Error: {detalle}", file=sys.stderr)
                            error_autenticacion = True
                            codigo_salida = 1
                            break
                        logger.warning("Error de Telegram durante polling: %s", exc)
                        evento_parada.wait(3.0)
            except (KeyboardInterrupt, _SenalApagado):
                logger.info("Señal de interrupción recibida. Cerrando el bot...")
            finally:
                evento_parada.set()
                if offset is not None and not error_autenticacion:
                    try:
                        telegram.obtener_actualizaciones(offset=offset, timeout=0)
                    except (ErrorTelegram, KeyboardInterrupt, _SenalApagado) as exc:
                        logger.warning(
                            "No se pudo confirmar el último offset (%s) al cerrar: %s",
                            offset,
                            exc,
                        )
                hilo_recordatorios.join(timeout=2.0)
                logger.info("Bot detenido correctamente.")
    finally:
        if tiene_sigterm and handler_sigterm_previo is not None:
            signal.signal(signal.SIGTERM, handler_sigterm_previo)

    return codigo_salida
