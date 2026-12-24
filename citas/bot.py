# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Flujo de conversación del bot de Telegram para clientes y dueño del negocio."""

from __future__ import annotations

import html
import logging
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from typing import Any

from citas.agenda import (
    Cita,
    asegurar_zona,
    calcular_huecos_libres,
    dias_con_huecos,
    formatear_fecha_corta,
    formatear_fecha_larga,
    formatear_horario_negocio,
    hueco_disponible,
    puede_cancelar_cliente,
)
from citas.almacen import AlmacenCitas, ErrorSolapamiento
from citas.config import ConfigNegocio, Servicio, parsear_hora
from citas.telegram import MAX_BYTES_CALLBACK, ErrorTelegram, ProtocoloTelegram, boton

logger = logging.getLogger(__name__)

COMANDOS_DUENO: frozenset[str] = frozenset(
    {"/hoy", "/manana", "/mañana", "/bloquear", "/desbloquear", "/cancelar"}
)


def _extraer_nombre_usuario(usuario: dict[str, Any] | None) -> str:
    """Obtiene un nombre legible del diccionario 'from' de Telegram."""
    if not isinstance(usuario, dict):
        return "Cliente"
    nombre = str(usuario.get("first_name") or "").strip()
    apellido = str(usuario.get("last_name") or "").strip()
    completo = f"{nombre} {apellido}".strip()
    if completo:
        return completo
    alias = str(usuario.get("username") or "").strip()
    return f"@{alias}" if alias else "Cliente"


def _agrupar_botones(
    botones: list[dict[str, str]], por_fila: int
) -> list[list[dict[str, str]]]:
    return [botones[i : i + por_fila] for i in range(0, len(botones), por_fila)]


def _es_entero_ascii(texto: str) -> bool:
    """Devuelve True solo si la cadena contiene dígitos ASCII (evita superíndices Unicode)."""
    return bool(texto) and texto.isascii() and texto.isdigit()


def _parsear_fecha_compacta(texto: str) -> date | None:
    if len(texto) != 8 or not _es_entero_ascii(texto):
        return None
    try:
        return date(int(texto[0:4]), int(texto[4:6]), int(texto[6:8]))
    except ValueError:
        return None


def _parsear_hora_compacta(texto: str) -> time | None:
    if len(texto) != 4 or not _es_entero_ascii(texto):
        return None
    try:
        return time(int(texto[0:2]), int(texto[2:4]))
    except ValueError:
        return None


def _normalizar_comando(texto: str) -> tuple[str, str]:
    """Extrae el comando normalizado (sin @BotName) y el resto del texto."""
    partes = texto.strip().split(maxsplit=1)
    if not partes:
        return "", ""
    comando = partes[0].split("@", 1)[0].lower()
    argumentos = partes[1].strip() if len(partes) > 1 else ""
    return comando, argumentos


class BotCitas:
    """Controlador principal de mensajes y callbacks del bot de citas."""

    def __init__(
        self,
        config: ConfigNegocio,
        almacen: AlmacenCitas,
        telegram: ProtocoloTelegram,
        *,
        admin_chat_id: int | None = None,
        reloj: Callable[[], datetime] | None = None,
    ) -> None:
        self.config = config
        self.almacen = almacen
        self.telegram = telegram
        self.admin_chat_id = admin_chat_id
        self._reloj = reloj or (lambda: datetime.now(self.config.zona_horaria))

    def ahora(self) -> datetime:
        """Devuelve la fecha y hora actuales en la zona horaria del negocio."""
        return asegurar_zona(self._reloj(), self.config.zona_horaria)

    def _es_dueno(self, chat_id: int) -> bool:
        return self.admin_chat_id is not None and chat_id == self.admin_chat_id

    def _teclado_menu_principal(self) -> list[list[dict[str, str]]]:
        return [
            [boton("Agendar cita", "m:ag")],
            [boton("Mis citas", "m:mc")],
            [boton("Ubicación y horario", "m:ub")],
        ]

    def _texto_menu_principal(self, nombre_cliente: str | None = None) -> str:
        negocio = html.escape(self.config.nombre)
        saludo = f"Hola, {html.escape(nombre_cliente)}." if nombre_cliente else "Hola."
        return (
            f"{saludo}\n"
            f"Bienvenido a <b>{negocio}</b>.\n\n"
            "Elige una opción para continuar:"
        )

    def _responder(
        self,
        chat_id: int,
        texto: str,
        teclado: list[list[dict[str, str]]] | None = None,
        message_id: int | None = None,
    ) -> None:
        if message_id is not None:
            try:
                self.telegram.editar_mensaje(chat_id, message_id, texto, teclado=teclado)
                return
            except ErrorTelegram as exc:
                if "message is not modified" in str(exc).lower():
                    return
                logger.debug("No se pudo editar el mensaje %s; se enviará uno nuevo.", message_id)
        self.telegram.enviar_mensaje(chat_id, texto, teclado=teclado)

    def _notificar_dueno(self, texto: str) -> None:
        if self.admin_chat_id is None:
            return
        try:
            self.telegram.enviar_mensaje(self.admin_chat_id, texto)
        except ErrorTelegram as exc:
            logger.warning("No se pudo enviar aviso al dueño: %s", exc)

    def procesar_lote(self, offset: int | None = None, timeout: int = 30) -> int | None:
        """Consulta un lote de actualizaciones por long polling y devuelve el nuevo offset."""
        actualizaciones = self.telegram.obtener_actualizaciones(offset=offset, timeout=timeout)
        nuevo_offset = offset
        for actualizacion in actualizaciones:
            update_id = actualizacion.get("update_id")
            if isinstance(update_id, int):
                siguiente = update_id + 1
                if nuevo_offset is None or siguiente > nuevo_offset:
                    nuevo_offset = siguiente
            self.procesar_actualizacion(actualizacion)
        return nuevo_offset

    def procesar_actualizacion(self, actualizacion: dict[str, Any]) -> None:
        """Procesa una actualización de Telegram (mensaje o callback_query)."""
        try:
            if "callback_query" in actualizacion:
                self._manejar_callback(actualizacion["callback_query"])
            elif "message" in actualizacion:
                self._manejar_mensaje(actualizacion["message"])
        except Exception:
            logger.exception("Error inesperado al procesar una actualización.")

    # ------------------------------------------------------------------
    # Mensajes de texto y comandos
    # ------------------------------------------------------------------

    def _manejar_mensaje(self, mensaje: dict[str, Any]) -> None:
        chat = mensaje.get("chat")
        if not isinstance(chat, dict) or not isinstance(chat.get("id"), int):
            return
        chat_id: int = chat["id"]
        texto = str(mensaje.get("text") or "").strip()
        nombre_cliente = _extraer_nombre_usuario(mensaje.get("from"))

        if not texto:
            self.telegram.enviar_mensaje(
                chat_id,
                self._texto_menu_principal(nombre_cliente),
                teclado=self._teclado_menu_principal(),
            )
            return

        comando, argumentos = _normalizar_comando(texto)
        if comando == "/start":
            self.telegram.enviar_mensaje(
                chat_id,
                self._texto_menu_principal(nombre_cliente),
                teclado=self._teclado_menu_principal(),
            )
            return

        if comando in COMANDOS_DUENO:
            if not self._es_dueno(chat_id):
                self.telegram.enviar_mensaje(chat_id, "Comando no disponible.")
                return
            self._manejar_comando_dueno(chat_id, comando, argumentos)
            return

        self.telegram.enviar_mensaje(
            chat_id,
            "Usa los botones del menú para agendar o consultar tus citas.",
            teclado=self._teclado_menu_principal(),
        )

    def _manejar_comando_dueno(self, chat_id: int, comando: str, argumentos: str) -> None:
        ahora = self.ahora()
        if comando == "/hoy":
            self._enviar_agenda_dia(chat_id, ahora.date(), "Agenda de hoy")
        elif comando in {"/manana", "/mañana"}:
            self._enviar_agenda_dia(chat_id, ahora.date() + timedelta(days=1), "Agenda de mañana")
        elif comando == "/bloquear":
            self._comando_bloquear(chat_id, argumentos)
        elif comando == "/desbloquear":
            self._comando_desbloquear(chat_id, argumentos)
        elif comando == "/cancelar":
            self._comando_cancelar_dueno(chat_id, argumentos)

    def _enviar_agenda_dia(self, chat_id: int, fecha: date, titulo: str) -> None:
        citas = self.almacen.listar_citas_dia(fecha, solo_confirmadas=True)
        bloqueos = self.almacen.listar_bloqueos_dia(fecha)

        lineas = [f"<b>{html.escape(titulo)} ({formatear_fecha_larga(fecha)})</b>"]
        if not citas:
            lineas.append("\nNo hay citas agendadas para este día.")
        else:
            lineas.append("")
            for cita in citas:
                hora_ini = cita.inicio.strftime("%H:%M")
                hora_fin = cita.fin.strftime("%H:%M")
                cliente = html.escape(cita.cliente_nombre)
                servicio = html.escape(cita.servicio_nombre)
                lineas.append(
                    f"• <b>{hora_ini}–{hora_fin}</b> | #{cita.id} {servicio} "
                    f"(${cita.precio_mxn} MXN) — {cliente}"
                )

        if bloqueos:
            lineas.append("\n<b>Bloqueos activos:</b>")
            for bloqueo in bloqueos:
                b_ini = bloqueo.inicio.strftime("%H:%M")
                b_fin = bloqueo.fin.strftime("%H:%M")
                extra = f" — {html.escape(bloqueo.motivo)}" if bloqueo.motivo else ""
                lineas.append(f"• Bloqueo #{bloqueo.id}: {b_ini}–{b_fin}{extra}")

        self.telegram.enviar_mensaje(chat_id, "\n".join(lineas))

    def _comando_bloquear(self, chat_id: int, argumentos: str) -> None:
        partes = argumentos.split(maxsplit=3)
        if len(partes) < 3:
            self.telegram.enviar_mensaje(
                chat_id,
                "Uso: <code>/bloquear AAAA-MM-DD HH:MM HH:MM [motivo]</code>\n"
                "Ejemplo: <code>/bloquear 2026-05-12 12:00 13:30 Comida</code>",
            )
            return

        fecha_str, inicio_str, fin_str = partes[0], partes[1], partes[2]
        motivo = partes[3].strip() if len(partes) > 3 else ""

        try:
            fecha = date.fromisoformat(fecha_str)
            hora_inicio = parsear_hora(inicio_str, "inicio")
            hora_fin = parsear_hora(fin_str, "fin")
        except ValueError:
            self.telegram.enviar_mensaje(
                chat_id,
                "Formato inválido. Usa <code>/bloquear AAAA-MM-DD HH:MM HH:MM [motivo]</code>.",
            )
            return

        inicio_dt = datetime.combine(fecha, hora_inicio, tzinfo=self.config.zona_horaria)
        fin_dt = datetime.combine(fecha, hora_fin, tzinfo=self.config.zona_horaria)
        if fin_dt <= inicio_dt:
            self.telegram.enviar_mensaje(
                chat_id,
                "La hora de fin debe ser posterior a la hora de inicio.",
            )
            return

        if fin_dt <= self.ahora():
            self.telegram.enviar_mensaje(
                chat_id,
                "No puedes bloquear una fecha u horario que ya pasó.",
            )
            return

        citas_solapadas = self.almacen.listar_citas_rango(
            inicio_dt, fin_dt, solo_confirmadas=True
        )
        bloqueo = self.almacen.crear_bloqueo(inicio_dt, fin_dt, motivo=motivo)
        extra = f"\nMotivo: {html.escape(bloqueo.motivo)}" if bloqueo.motivo else ""
        aviso_citas = ""
        if citas_solapadas:
            detalles = "\n".join(
                f"• #{c.id} {c.inicio.strftime('%H:%M')}–{c.fin.strftime('%H:%M')} "
                f"— {html.escape(c.cliente_nombre)} ({html.escape(c.servicio_nombre)})"
                for c in citas_solapadas
            )
            aviso_citas = (
                "\n\n<b>Aviso:</b> este bloqueo coincide con citas ya confirmadas "
                "(siguen activas; usa <code>/cancelar ID motivo</code> si necesitas cancelarlas):\n"
                f"{detalles}"
            )
        self.telegram.enviar_mensaje(
            chat_id,
            f"Bloqueo <b>#{bloqueo.id}</b> registrado.\n"
            f"Fecha: {formatear_fecha_larga(fecha)}\n"
            f"Horario: {hora_inicio.strftime('%H:%M')}–{hora_fin.strftime('%H:%M')}"
            f"{extra}{aviso_citas}",
        )

    def _comando_desbloquear(self, chat_id: int, argumentos: str) -> None:
        if not argumentos:
            bloqueos = self.almacen.listar_bloqueos_futuros(self.ahora())
            if not bloqueos:
                self.telegram.enviar_mensaje(chat_id, "No hay bloqueos activos registrados.")
                return
            lineas = ["<b>Bloqueos activos:</b>\n"]
            botones: list[list[dict[str, str]]] = []
            for bloqueo in bloqueos[:10]:
                fecha_txt = bloqueo.inicio.strftime("%Y-%m-%d")
                rango_txt = f"{bloqueo.inicio.strftime('%H:%M')}–{bloqueo.fin.strftime('%H:%M')}"
                extra = f" ({html.escape(bloqueo.motivo)})" if bloqueo.motivo else ""
                lineas.append(f"• #{bloqueo.id}: {fecha_txt} {rango_txt}{extra}")
                botones.append(
                    [boton(f"Quitar bloqueo #{bloqueo.id} ({fecha_txt})", f"db:{bloqueo.id}")]
                )
            lineas.append("\nTambién puedes usar <code>/desbloquear ID</code>.")
            self.telegram.enviar_mensaje(chat_id, "\n".join(lineas), teclado=botones)
            return

        if not _es_entero_ascii(argumentos):
            self.telegram.enviar_mensaje(chat_id, "Uso: <code>/desbloquear ID</code>")
            return

        bloqueo_id = int(argumentos)
        if self.almacen.eliminar_bloqueo(bloqueo_id):
            self.telegram.enviar_mensaje(chat_id, f"Bloqueo <b>#{bloqueo_id}</b> eliminado.")
        else:
            self.telegram.enviar_mensaje(
                chat_id, f"No encontré ningún bloqueo con el ID <b>#{bloqueo_id}</b>."
            )

    def _comando_cancelar_dueno(self, chat_id: int, argumentos: str) -> None:
        partes = argumentos.split(maxsplit=1)
        if len(partes) < 2 or not _es_entero_ascii(partes[0]) or not partes[1].strip():
            self.telegram.enviar_mensaje(
                chat_id,
                "Uso: <code>/cancelar ID motivo</code>\n"
                "Ejemplo: <code>/cancelar 12 Cambio de horario del local</code>",
            )
            return

        cita_id = int(partes[0])
        motivo = partes[1].strip()
        cita = self.almacen.obtener_cita(cita_id)
        if cita is None:
            self.telegram.enviar_mensaje(
                chat_id, f"No encontré la cita <b>#{cita_id}</b>."
            )
            return
        if cita.estado != "confirmada":
            self.telegram.enviar_mensaje(
                chat_id,
                f"La cita <b>#{cita_id}</b> ya está en estado <i>{html.escape(cita.estado)}</i>.",
            )
            return

        cancelada = self.almacen.cancelar_cita(cita_id, motivo=motivo)
        if cancelada is None:
            self.telegram.enviar_mensaje(chat_id, f"No se pudo cancelar la cita #{cita_id}.")
            return

        negocio = html.escape(self.config.nombre)
        servicio = html.escape(cancelada.servicio_nombre)
        fecha_txt = formatear_fecha_larga(cancelada.inicio.date())
        hora_txt = cancelada.inicio.strftime("%H:%M")

        aviso_cliente = (
            f"Tu cita <b>#{cancelada.id}</b> en <b>{negocio}</b> fue cancelada por el negocio.\n\n"
            f"Servicio: {servicio}\n"
            f"Fecha: {fecha_txt} a las {hora_txt}\n"
            f"Motivo: {html.escape(motivo)}\n\n"
            "Si deseas reagendar, toca el botón de abajo."
        )
        try:
            self.telegram.enviar_mensaje(
                cancelada.chat_id,
                aviso_cliente,
                teclado=[[boton("Agendar nueva cita", "m:ag")]],
            )
        except ErrorTelegram as exc:
            logger.warning("No se pudo avisar al cliente de la cita #%s: %s", cita_id, exc)

        self.telegram.enviar_mensaje(
            chat_id,
            f"Cita <b>#{cancelada.id}</b> cancelada y aviso enviado a "
            f"{html.escape(cancelada.cliente_nombre)}.",
        )

    # ------------------------------------------------------------------
    # Callbacks de teclados en línea
    # ------------------------------------------------------------------

    def _manejar_callback(self, callback: dict[str, Any]) -> None:
        callback_id = str(callback.get("id") or "")
        datos = callback.get("data")
        mensaje = callback.get("message")
        chat = mensaje.get("chat") if isinstance(mensaje, dict) else None
        if not isinstance(chat, dict) or not isinstance(chat.get("id"), int):
            if callback_id:
                self.telegram.responder_callback(callback_id)
            return

        chat_id: int = chat["id"]
        message_id = mensaje.get("message_id") if isinstance(mensaje, dict) else None
        if not isinstance(message_id, int):
            message_id = None
        nombre_cliente = _extraer_nombre_usuario(callback.get("from"))

        if callback_id:
            try:
                self.telegram.responder_callback(callback_id)
            except ErrorTelegram as exc:
                logger.warning("Error al responder callback %s: %s", callback_id, exc)

        if (
            not isinstance(datos, str)
            or not datos
            or len(datos.encode("utf-8")) > MAX_BYTES_CALLBACK
        ):
            self._enviar_callback_invalido(chat_id, message_id)
            return

        partes = datos.split(":")
        accion = partes[0]

        if accion == "m" and len(partes) == 2:
            sub = partes[1]
            if sub == "in":
                self._responder(
                    chat_id,
                    self._texto_menu_principal(nombre_cliente),
                    teclado=self._teclado_menu_principal(),
                    message_id=message_id,
                )
                return
            if sub == "ag":
                self._mostrar_servicios(chat_id, message_id)
                return
            if sub == "mc":
                self._mostrar_mis_citas(chat_id, message_id)
                return
            if sub == "ub":
                self._mostrar_ubicacion_horario(chat_id, message_id)
                return

        elif accion == "s" and len(partes) == 2:
            self._mostrar_dias(chat_id, partes[1], message_id)
            return

        elif accion == "d" and len(partes) == 3:
            self._mostrar_horas(chat_id, partes[1], partes[2], message_id)
            return

        elif accion == "h" and len(partes) == 4:
            self._mostrar_confirmacion(chat_id, partes[1], partes[2], partes[3], message_id)
            return

        elif accion == "c" and len(partes) == 4:
            self._confirmar_cita(
                chat_id, nombre_cliente, partes[1], partes[2], partes[3], message_id
            )
            return

        elif accion == "x" and len(partes) == 2:
            self._cancelar_cita_cliente(chat_id, partes[1], message_id)
            return

        elif accion == "db" and len(partes) == 2:
            self._desbloquear_por_callback(chat_id, partes[1], message_id)
            return

        self._enviar_callback_invalido(chat_id, message_id)

    def _enviar_callback_invalido(self, chat_id: int, message_id: int | None) -> None:
        self._responder(
            chat_id,
            "Esa opción ya no es válida o caducó. Usa el menú para continuar.",
            teclado=self._teclado_menu_principal(),
            message_id=message_id,
        )

    def _mostrar_ubicacion_horario(self, chat_id: int, message_id: int | None) -> None:
        negocio = html.escape(self.config.nombre)
        direccion = html.escape(self.config.direccion)
        horario_txt = html.escape(formatear_horario_negocio(self.config))
        servicios_txt = "\n".join(
            f"• {html.escape(s.nombre)} ({s.duracion_min} min) — ${s.precio_mxn} MXN"
            for s in self.config.servicios
        )
        texto = (
            f"<b>{negocio}</b>\n\n"
            f"<b>Dirección:</b> {direccion}\n\n"
            f"<b>Horario:</b>\n{horario_txt}\n\n"
            f"<b>Servicios:</b>\n{servicios_txt}"
        )
        teclado = [
            [boton("Agendar cita", "m:ag")],
            [boton("Volver al menú", "m:in")],
        ]
        self._responder(chat_id, texto, teclado=teclado, message_id=message_id)

    def _mostrar_servicios(self, chat_id: int, message_id: int | None) -> None:
        filas = [
            [
                boton(
                    f"{s.nombre} ({s.duracion_min} min · ${s.precio_mxn} MXN)",
                    f"s:{s.id}",
                )
            ]
            for s in self.config.servicios
        ]
        filas.append([boton("Volver al menú", "m:in")])
        self._responder(
            chat_id,
            "<b>Paso 1 de 4:</b> Elige el servicio que deseas agendar:",
            teclado=filas,
            message_id=message_id,
        )

    def _obtener_contexto_disponibilidad(
        self, fecha_inicio: date, dias: int
    ) -> tuple[list[Cita], list[Any]]:
        inicio_dt = datetime.combine(fecha_inicio, time(0, 0), tzinfo=self.config.zona_horaria)
        fin_dt = inicio_dt + timedelta(days=dias + 1)
        citas = self.almacen.listar_citas_rango(inicio_dt, fin_dt, solo_confirmadas=True)
        bloqueos = self.almacen.listar_bloqueos_rango(inicio_dt, fin_dt)
        return citas, bloqueos

    def _mostrar_dias(self, chat_id: int, servicio_id: str, message_id: int | None) -> None:
        servicio = self.config.obtener_servicio(servicio_id)
        if servicio is None:
            self._enviar_callback_invalido(chat_id, message_id)
            return

        ahora = self.ahora()
        citas, bloqueos = self._obtener_contexto_disponibilidad(
            ahora.date(), self.config.dias_maximos_adelante
        )
        fechas = dias_con_huecos(self.config, servicio, citas, bloqueos, ahora)

        if not fechas:
            self._responder(
                chat_id,
                f"Por ahora no hay días con horarios libres para "
                f"<b>{html.escape(servicio.nombre)}</b>.",
                teclado=[
                    [boton("Elegir otro servicio", "m:ag")],
                    [boton("Volver al menú", "m:in")],
                ],
                message_id=message_id,
            )
            return

        botones_dias = [
            boton(formatear_fecha_corta(f), f"d:{servicio.id}:{f.strftime('%Y%m%d')}")
            for f in fechas
        ]
        teclado = _agrupar_botones(botones_dias, 2)
        teclado.append([boton("Cambiar servicio", "m:ag"), boton("Menú", "m:in")])
        self._responder(
            chat_id,
            f"<b>Paso 2 de 4:</b> {html.escape(servicio.nombre)} "
            f"({servicio.duracion_min} min · ${servicio.precio_mxn} MXN)\n"
            "Elige un día disponible:",
            teclado=teclado,
            message_id=message_id,
        )

    def _mostrar_horas(
        self,
        chat_id: int,
        servicio_id: str,
        fecha_compacta: str,
        message_id: int | None,
    ) -> None:
        servicio = self.config.obtener_servicio(servicio_id)
        fecha = _parsear_fecha_compacta(fecha_compacta)
        if servicio is None or fecha is None:
            self._enviar_callback_invalido(chat_id, message_id)
            return

        ahora = self.ahora()
        citas = self.almacen.listar_citas_dia(fecha, solo_confirmadas=True)
        bloqueos = self.almacen.listar_bloqueos_dia(fecha)
        huecos = calcular_huecos_libres(self.config, servicio, fecha, citas, bloqueos, ahora)

        if not huecos:
            self._responder(
                chat_id,
                f"Ya no quedan horarios libres el <b>{formatear_fecha_larga(fecha)}</b> "
                f"para {html.escape(servicio.nombre)}. Elige otro día, por favor.",
                teclado=[
                    [boton("Elegir otro día", f"s:{servicio.id}")],
                    [boton("Menú principal", "m:in")],
                ],
                message_id=message_id,
            )
            return

        botones_horas = [
            boton(
                h.inicio.strftime("%H:%M"),
                f"h:{servicio.id}:{fecha_compacta}:{h.inicio.strftime('%H%M')}",
            )
            for h in huecos
        ]
        teclado = _agrupar_botones(botones_horas, 3)
        teclado.append([boton("Cambiar día", f"s:{servicio.id}"), boton("Menú", "m:in")])
        self._responder(
            chat_id,
            f"<b>Paso 3 de 4:</b> {html.escape(servicio.nombre)}\n"
            f"Día: <b>{formatear_fecha_larga(fecha)}</b>\n"
            "Elige la hora:",
            teclado=teclado,
            message_id=message_id,
        )

    def _mostrar_confirmacion(
        self,
        chat_id: int,
        servicio_id: str,
        fecha_compacta: str,
        hora_compacta: str,
        message_id: int | None,
    ) -> None:
        servicio = self.config.obtener_servicio(servicio_id)
        fecha = _parsear_fecha_compacta(fecha_compacta)
        hora = _parsear_hora_compacta(hora_compacta)
        if servicio is None or fecha is None or hora is None:
            self._enviar_callback_invalido(chat_id, message_id)
            return

        inicio = datetime.combine(fecha, hora, tzinfo=self.config.zona_horaria)
        ahora = self.ahora()
        citas = self.almacen.listar_citas_dia(fecha, solo_confirmadas=True)
        bloqueos = self.almacen.listar_bloqueos_dia(fecha)

        if not hueco_disponible(self.config, servicio, inicio, citas, bloqueos, ahora):
            self._responder_hueco_ocupado(chat_id, servicio, fecha, message_id)
            return

        texto = (
            "<b>Paso 4 de 4: Confirma tu cita</b>\n\n"
            f"Servicio: <b>{html.escape(servicio.nombre)}</b> ({servicio.duracion_min} min)\n"
            f"Día: <b>{formatear_fecha_larga(fecha)}</b>\n"
            f"Hora: <b>{hora.strftime('%H:%M')}</b>\n"
            f"Precio: <b>${servicio.precio_mxn} MXN</b>\n"
            f"Lugar: {html.escape(self.config.direccion)}"
        )
        teclado = [
            [boton("Confirmar cita", f"c:{servicio.id}:{fecha_compacta}:{hora_compacta}")],
            [
                boton("Cambiar hora", f"d:{servicio.id}:{fecha_compacta}"),
                boton("Cancelar", "m:in"),
            ],
        ]
        self._responder(chat_id, texto, teclado=teclado, message_id=message_id)

    def _responder_hueco_ocupado(
        self,
        chat_id: int,
        servicio: Servicio,
        fecha: date,
        message_id: int | None,
    ) -> None:
        self._responder(
            chat_id,
            "Ese horario acaba de ocuparse o ya no está disponible. "
            "Por favor elige otra hora.",
            teclado=[
                [boton("Ver horarios del día", f"d:{servicio.id}:{fecha.strftime('%Y%m%d')}")],
                [boton("Elegir otro día", f"s:{servicio.id}")],
                [boton("Menú principal", "m:in")],
            ],
            message_id=message_id,
        )

    def _confirmar_cita(
        self,
        chat_id: int,
        nombre_cliente: str,
        servicio_id: str,
        fecha_compacta: str,
        hora_compacta: str,
        message_id: int | None,
    ) -> None:
        servicio = self.config.obtener_servicio(servicio_id)
        fecha = _parsear_fecha_compacta(fecha_compacta)
        hora = _parsear_hora_compacta(hora_compacta)
        if servicio is None or fecha is None or hora is None:
            self._enviar_callback_invalido(chat_id, message_id)
            return

        inicio = datetime.combine(fecha, hora, tzinfo=self.config.zona_horaria)
        fin = inicio + timedelta(minutes=servicio.duracion_min)
        ahora = self.ahora()

        citas = self.almacen.listar_citas_dia(fecha, solo_confirmadas=True)
        bloqueos = self.almacen.listar_bloqueos_dia(fecha)
        if not hueco_disponible(self.config, servicio, inicio, citas, bloqueos, ahora):
            self._responder_hueco_ocupado(chat_id, servicio, fecha, message_id)
            return

        try:
            cita = self.almacen.crear_cita(
                chat_id=chat_id,
                cliente_nombre=nombre_cliente,
                servicio_id=servicio.id,
                servicio_nombre=servicio.nombre,
                precio_mxn=servicio.precio_mxn,
                inicio=inicio,
                fin=fin,
                ahora=ahora,
            )
        except ErrorSolapamiento:
            self._responder_hueco_ocupado(chat_id, servicio, fecha, message_id)
            return

        cliente_esc = html.escape(cita.cliente_nombre)
        servicio_esc = html.escape(cita.servicio_nombre)
        fecha_txt = formatear_fecha_larga(cita.inicio.date())
        hora_txt = cita.inicio.strftime("%H:%M")

        texto_cliente = (
            f"<b>Cita confirmada (#{cita.id})</b>\n\n"
            f"Gracias, {cliente_esc}. Te esperamos en <b>{html.escape(self.config.nombre)}</b>.\n\n"
            f"Servicio: {servicio_esc}\n"
            f"Día: {fecha_txt}\n"
            f"Hora: {hora_txt}\n"
            f"Precio: ${cita.precio_mxn} MXN\n"
            f"Dirección: {html.escape(self.config.direccion)}\n\n"
            f"Puedes cancelar hasta {self.config.horas_minimas_cancelacion} h antes "
            "desde Mis citas."
        )
        self._responder(
            chat_id,
            texto_cliente,
            teclado=[
                [boton("Mis citas", "m:mc")],
                [boton("Menú principal", "m:in")],
            ],
            message_id=message_id,
        )

        self._notificar_dueno(
            f"<b>Nueva cita #{cita.id}</b>\n"
            f"Cliente: {cliente_esc}\n"
            f"Servicio: {servicio_esc} (${cita.precio_mxn} MXN)\n"
            f"Fecha: {fecha_txt} a las {hora_txt}"
        )

    def _mostrar_mis_citas(self, chat_id: int, message_id: int | None) -> None:
        ahora = self.ahora()
        citas = self.almacen.listar_citas_futuras_cliente(chat_id, ahora)
        if not citas:
            self._responder(
                chat_id,
                "No tienes citas próximas agendadas.",
                teclado=[
                    [boton("Agendar cita", "m:ag")],
                    [boton("Menú principal", "m:in")],
                ],
                message_id=message_id,
            )
            return

        lineas = ["<b>Tus citas próximas:</b>\n"]
        teclado: list[list[dict[str, str]]] = []
        hay_no_cancelables = False

        for cita in citas:
            fecha_txt = formatear_fecha_corta(cita.inicio.date())
            hora_txt = cita.inicio.strftime("%H:%M")
            servicio_esc = html.escape(cita.servicio_nombre)
            cancelable = puede_cancelar_cliente(cita, self.config, ahora)
            nota = "" if cancelable else " <i>(ya no cancelable en línea)</i>"
            lineas.append(
                f"• <b>#{cita.id}</b> {servicio_esc} — {fecha_txt} {hora_txt} "
                f"(${cita.precio_mxn} MXN){nota}"
            )
            if cancelable:
                etiqueta = f"Cancelar #{cita.id} ({fecha_txt} {hora_txt})"
                teclado.append([boton(etiqueta, f"x:{cita.id}")])
            else:
                hay_no_cancelables = True

        if hay_no_cancelables:
            lineas.append(
                f"\nLas citas con menos de {self.config.horas_minimas_cancelacion} h "
                "de anticipación ya no pueden cancelarse desde aquí."
            )

        teclado.append([boton("Agendar otra cita", "m:ag"), boton("Menú", "m:in")])
        self._responder(chat_id, "\n".join(lineas), teclado=teclado, message_id=message_id)

    def _cancelar_cita_cliente(
        self, chat_id: int, cita_id_str: str, message_id: int | None
    ) -> None:
        if not _es_entero_ascii(cita_id_str):
            self._enviar_callback_invalido(chat_id, message_id)
            return

        cita_id = int(cita_id_str)
        cita = self.almacen.obtener_cita(cita_id)
        if cita is None or cita.chat_id != chat_id:
            self._responder(
                chat_id,
                "No encontré esa cita en tu cuenta.",
                teclado=[
                    [boton("Mis citas", "m:mc")],
                    [boton("Menú principal", "m:in")],
                ],
                message_id=message_id,
            )
            return

        if cita.estado != "confirmada":
            self._responder(
                chat_id,
                "Esa cita ya no está activa.",
                teclado=[
                    [boton("Mis citas", "m:mc")],
                    [boton("Menú principal", "m:in")],
                ],
                message_id=message_id,
            )
            return

        ahora = self.ahora()
        if not puede_cancelar_cliente(cita, self.config, ahora):
            self._responder(
                chat_id,
                f"Solo es posible cancelar con al menos {self.config.horas_minimas_cancelacion} h "
                "de anticipación.",
                teclado=[
                    [boton("Mis citas", "m:mc")],
                    [boton("Menú principal", "m:in")],
                ],
                message_id=message_id,
            )
            return

        cancelada = self.almacen.cancelar_cita(cita.id, motivo="Cancelada por el cliente")
        if cancelada is None:
            self._responder(
                chat_id,
                "Esa cita ya había sido cancelada.",
                teclado=[[boton("Menú principal", "m:in")]],
                message_id=message_id,
            )
            return

        fecha_txt = formatear_fecha_larga(cancelada.inicio.date())
        hora_txt = cancelada.inicio.strftime("%H:%M")
        servicio_esc = html.escape(cancelada.servicio_nombre)

        self._responder(
            chat_id,
            f"Tu cita <b>#{cancelada.id}</b> ({servicio_esc}, {fecha_txt} a las {hora_txt}) "
            "fue cancelada correctamente.",
            teclado=[
                [boton("Agendar nueva cita", "m:ag")],
                [boton("Menú principal", "m:in")],
            ],
            message_id=message_id,
        )

        self._notificar_dueno(
            f"<b>Cita cancelada #{cancelada.id}</b>\n"
            f"Cliente: {html.escape(cancelada.cliente_nombre)}\n"
            f"Servicio: {servicio_esc}\n"
            f"Fecha: {fecha_txt} a las {hora_txt}"
        )

    def _desbloquear_por_callback(
        self, chat_id: int, bloqueo_id_str: str, message_id: int | None
    ) -> None:
        if not self._es_dueno(chat_id):
            self._responder(chat_id, "Comando no disponible.", message_id=message_id)
            return
        if not _es_entero_ascii(bloqueo_id_str):
            self._enviar_callback_invalido(chat_id, message_id)
            return
        bloqueo_id = int(bloqueo_id_str)
        if self.almacen.eliminar_bloqueo(bloqueo_id):
            self._responder(
                chat_id, f"Bloqueo <b>#{bloqueo_id}</b> eliminado.", message_id=message_id
            )
        else:
            self._responder(
                chat_id,
                f"El bloqueo <b>#{bloqueo_id}</b> ya no existe.",
                message_id=message_id,
            )
