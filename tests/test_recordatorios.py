# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Pruebas de envío único de recordatorios (24 h y 2 h) y persistencia ante reinicios."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from citas.almacen import AlmacenCitas
from citas.config import ConfigNegocio
from citas.recordatorios import ServicioRecordatorios
from tests.conftest import TelegramFalso


def test_recordatorios_una_sola_vez_y_sin_repetir_tras_reinicio(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    ruta_db = tmp_path / "rec.db"
    tz = config_ejemplo.zona_horaria
    inicio_cita = datetime(2026, 5, 6, 10, 0, tzinfo=tz)
    fin_cita = datetime(2026, 5, 6, 10, 30, tzinfo=tz)
    creacion = datetime(2026, 5, 4, 9, 0, tzinfo=tz)

    tg = TelegramFalso()

    # Primera sesión del proceso: 23 h antes de la cita
    reloj = [datetime(2026, 5, 5, 11, 0, tzinfo=tz)]
    with AlmacenCitas(ruta_db, tz) as almacen:
        cita = almacen.crear_cita(
            chat_id=101,
            cliente_nombre="Lucía",
            servicio_id="corte",
            servicio_nombre="Corte clásico",
            precio_mxn=180,
            inicio=inicio_cita,
            fin=fin_cita,
            ahora=creacion,
        )
        servicio = ServicioRecordatorios(config_ejemplo, almacen, tg, reloj=lambda: reloj[0])
        assert servicio.procesar_pendientes() == 1
        assert len(tg.mensajes_enviados) == 1
        assert "mañana" in tg.mensajes_enviados[0]["texto"]

        # Segunda ejecución en el mismo minuto no vuelve a enviar
        assert servicio.procesar_pendientes() == 0
        assert len(tg.mensajes_enviados) == 1

    # Simulamos un reinicio completo abriendo de nuevo la base de datos
    with AlmacenCitas(ruta_db, tz) as almacen_reiniciado:
        servicio2 = ServicioRecordatorios(
            config_ejemplo, almacen_reiniciado, tg, reloj=lambda: reloj[0]
        )
        assert servicio2.procesar_pendientes() == 0
        assert len(tg.mensajes_enviados) == 1

        # Avanzamos el reloj a 1h 30m antes -> debe enviar solo el recordatorio de 2 h
        reloj[0] = datetime(2026, 5, 6, 8, 30, tzinfo=tz)
        assert servicio2.procesar_pendientes() == 1
        assert len(tg.mensajes_enviados) == 2
        assert "menos de 2 horas" in tg.mensajes_enviados[1]["texto"]

        # No repite el recordatorio de 2 h
        assert servicio2.procesar_pendientes() == 0
        assert len(tg.mensajes_enviados) == 2

        cita_final = almacen_reiniciado.obtener_cita(cita.id)
        assert cita_final is not None
        assert cita_final.recordatorio_24h_enviado is True
        assert cita_final.recordatorio_2h_enviado is True


def test_no_envia_recordatorios_para_canceladas_ni_pasadas(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    tz = config_ejemplo.zona_horaria
    creacion = datetime(2026, 5, 4, 9, 0, tzinfo=tz)
    ahora = datetime(2026, 5, 5, 11, 0, tzinfo=tz)
    tg = TelegramFalso()

    with AlmacenCitas(tmp_path / "rec_skip.db", tz) as almacen:
        # Cita cancelada dentro de la ventana de 24 h
        cancelada = almacen.crear_cita(
            chat_id=101,
            cliente_nombre="Ana",
            servicio_id="corte",
            servicio_nombre="Corte clásico",
            precio_mxn=180,
            inicio=datetime(2026, 5, 6, 10, 0, tzinfo=tz),
            fin=datetime(2026, 5, 6, 10, 30, tzinfo=tz),
            ahora=creacion,
        )
        almacen.cancelar_cita(cancelada.id, motivo="Cancelada")

        # Cita ya pasada
        pasada = almacen.crear_cita(
            chat_id=102,
            cliente_nombre="Beto",
            servicio_id="corte",
            servicio_nombre="Corte clásico",
            precio_mxn=180,
            inicio=datetime(2026, 5, 5, 10, 0, tzinfo=tz),
            fin=datetime(2026, 5, 5, 10, 30, tzinfo=tz),
            ahora=creacion,
        )

        servicio = ServicioRecordatorios(config_ejemplo, almacen, tg, reloj=lambda: ahora)
        assert servicio.procesar_pendientes() == 0
        assert tg.mensajes_enviados == []

        cita_pasada = almacen.obtener_cita(pasada.id)
        assert cita_pasada is not None and cita_pasada.estado == "completada"


def test_recordatorio_24h_omitido_si_se_reservo_con_menos_de_24h(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    tz = config_ejemplo.zona_horaria
    # Cita reservada a las 10:00 para las 18:00 del mismo día (8 h de antelación)
    creacion = datetime(2026, 5, 5, 10, 0, tzinfo=tz)
    inicio_cita = datetime(2026, 5, 5, 18, 0, tzinfo=tz)
    fin_cita = datetime(2026, 5, 5, 18, 30, tzinfo=tz)
    tg = TelegramFalso()
    reloj = [datetime(2026, 5, 5, 10, 5, tzinfo=tz)]

    with AlmacenCitas(tmp_path / "rec_mismo_dia.db", tz) as almacen:
        almacen.crear_cita(
            chat_id=101,
            cliente_nombre="Lucía",
            servicio_id="corte",
            servicio_nombre="Corte clásico",
            precio_mxn=180,
            inicio=inicio_cita,
            fin=fin_cita,
            ahora=creacion,
        )
        servicio = ServicioRecordatorios(config_ejemplo, almacen, tg, reloj=lambda: reloj[0])

        # No debe enviar aviso de 24 h (ni decir "mañana")
        assert servicio.procesar_pendientes() == 0
        assert tg.mensajes_enviados == []

        # Al entrar en la ventana de 2 h sí envía el aviso con "hoy", fecha y hora explícitas
        reloj[0] = datetime(2026, 5, 5, 16, 30, tzinfo=tz)
        assert servicio.procesar_pendientes() == 1
        assert len(tg.mensajes_enviados) == 1
        texto = tg.mensajes_enviados[0]["texto"]
        assert "menos de 2 horas" in texto
        assert "hoy" in texto
        assert "Martes 5 may 2026" in texto
        assert "18:00" in texto


def test_recordatorio_24h_dice_hoy_si_se_dispara_el_mismo_dia(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    tz = config_ejemplo.zona_horaria
    # Cita creada con más de 24 h de antelación, pero el proceso arranca el mismo día a las 09:00
    creacion = datetime(2026, 5, 3, 10, 0, tzinfo=tz)
    inicio_cita = datetime(2026, 5, 5, 18, 0, tzinfo=tz)
    fin_cita = datetime(2026, 5, 5, 18, 30, tzinfo=tz)
    ahora = datetime(2026, 5, 5, 9, 0, tzinfo=tz)
    tg = TelegramFalso()

    with AlmacenCitas(tmp_path / "rec_hoy.db", tz) as almacen:
        almacen.crear_cita(
            chat_id=101,
            cliente_nombre="Lucía",
            servicio_id="corte",
            servicio_nombre="Corte clásico",
            precio_mxn=180,
            inicio=inicio_cita,
            fin=fin_cita,
            ahora=creacion,
        )
        servicio = ServicioRecordatorios(config_ejemplo, almacen, tg, reloj=lambda: ahora)
        assert servicio.procesar_pendientes() == 1
        texto = tg.mensajes_enviados[0]["texto"]
        assert "hoy" in texto
        assert "mañana" not in texto
        assert "Martes 5 may 2026" in texto
        assert "18:00" in texto


def test_recordatorio_2h_omitido_si_se_reservo_con_menos_de_2h(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    tz = config_ejemplo.zona_horaria
    # Reserva a las 16:30 para las 18:00: la confirmación ya sirve de aviso.
    creacion = datetime(2026, 5, 5, 16, 30, tzinfo=tz)
    tg = TelegramFalso()
    with AlmacenCitas(tmp_path / "rec_2h.db", tz) as almacen:
        almacen.crear_cita(
            chat_id=102,
            cliente_nombre="Luis",
            servicio_id="corte",
            servicio_nombre="Corte clásico",
            precio_mxn=180,
            inicio=datetime(2026, 5, 5, 18, 0, tzinfo=tz),
            fin=datetime(2026, 5, 5, 18, 30, tzinfo=tz),
            ahora=creacion,
        )
        servicio = ServicioRecordatorios(
            config_ejemplo, almacen, tg, reloj=lambda: datetime(2026, 5, 5, 16, 35, tzinfo=tz)
        )
        assert servicio.procesar_pendientes() == 0
        assert tg.mensajes_enviados == []
