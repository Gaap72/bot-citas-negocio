# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Envío automático de recordatorios 24 h y 2 h antes de cada cita."""

from __future__ import annotations

import html
import logging
import threading
from collections.abc import Callable
from datetime import datetime, timedelta

from citas.agenda import Cita, asegurar_zona, formatear_fecha_larga
from citas.almacen import AlmacenCitas, TipoRecordatorio
from citas.config import ConfigNegocio
from citas.telegram import ErrorTelegram, ProtocoloTelegram

logger = logging.getLogger(__name__)


class ServicioRecordatorios:
    """Revisa citas próximas y envía recordatorios una sola vez por cita y ventana."""

    def __init__(
        self,
        config: ConfigNegocio,
        almacen: AlmacenCitas,
        telegram: ProtocoloTelegram,
        *,
        reloj: Callable[[], datetime] | None = None,
    ) -> None:
        self.config = config
        self.almacen = almacen
        self.telegram = telegram
        self._reloj = reloj or (lambda: datetime.now(self.config.zona_horaria))

    def _texto_recordatorio(
        self, cita: Cita, tipo: TipoRecordatorio, ahora: datetime
    ) -> str:
        negocio = html.escape(self.config.nombre)
        direccion = html.escape(self.config.direccion)
        cliente = html.escape(cita.cliente_nombre)
        servicio = html.escape(cita.servicio_nombre)
        fecha_cita = cita.inicio.date()
        hoy = ahora.date()
        fecha_txt = formatear_fecha_larga(fecha_cita)
        hora_txt = cita.inicio.strftime("%H:%M")

        if fecha_cita == hoy:
            ref_dia = "hoy"
        elif fecha_cita == hoy + timedelta(days=1):
            ref_dia = "mañana"
        else:
            ref_dia = f"el {fecha_txt}"

        if tipo == "24h":
            if ref_dia in {"hoy", "mañana"}:
                encabezado = (
                    f"Recordatorio: tu cita es {ref_dia} ({fecha_txt}) a las {hora_txt}."
                )
            else:
                encabezado = f"Recordatorio: tu cita es {ref_dia} a las {hora_txt}."
        else:
            if ref_dia in {"hoy", "mañana"}:
                encabezado = (
                    f"Recordatorio: tu cita es en menos de 2 horas "
                    f"({ref_dia}, {fecha_txt} a las {hora_txt})."
                )
            else:
                encabezado = (
                    f"Recordatorio: tu cita es en menos de 2 horas "
                    f"({fecha_txt} a las {hora_txt})."
                )

        return (
            f"<b>{encabezado}</b>\n\n"
            f"Hola, {cliente}. Te esperamos en <b>{negocio}</b>.\n\n"
            f"Servicio: {servicio}\n"
            f"Fecha: {fecha_txt}\n"
            f"Hora: {hora_txt}\n"
            f"Dirección: {direccion}"
        )

    def procesar_pendientes(self) -> int:
        """Marca citas pasadas como completadas y envía los recordatorios pendientes."""
        ahora = asegurar_zona(self._reloj(), self.config.zona_horaria)
        self.almacen.marcar_completadas(ahora)

        enviados = 0
        for tipo in ("24h", "2h"):
            tipo_rec: TipoRecordatorio = tipo
            pendientes = self.almacen.obtener_citas_para_recordatorio(ahora, tipo_rec)
            for cita in pendientes:
                texto = self._texto_recordatorio(cita, tipo_rec, ahora)
                try:
                    self.telegram.enviar_mensaje(cita.chat_id, texto)
                except ErrorTelegram as exc:
                    logger.warning(
                        "No se pudo enviar recordatorio %s para la cita #%s: %s",
                        tipo_rec,
                        cita.id,
                        exc,
                    )
                    continue
                if self.almacen.marcar_recordatorio_enviado(cita.id, tipo_rec):
                    enviados += 1
        return enviados

    def ejecutar_bucle(
        self, evento_parada: threading.Event, intervalo_seg: float = 60.0
    ) -> None:
        """Ejecuta revisiones periódicas hasta que se active el evento de parada."""
        while not evento_parada.is_set():
            try:
                self.procesar_pendientes()
            except Exception:
                logger.exception("Error inesperado durante la revisión de recordatorios.")
            evento_parada.wait(intervalo_seg)
