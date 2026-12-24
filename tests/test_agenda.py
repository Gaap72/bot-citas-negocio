# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Pruebas unitarias de la lógica pura de agenda y cálculo de huecos."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from citas.agenda import (
    Bloqueo,
    Cita,
    calcular_huecos_libres,
    dias_con_huecos,
    puede_cancelar_cliente,
)
from citas.config import ConfigNegocio


def _dt(
    config: ConfigNegocio, anio: int, mes: int, dia: int, hora: int, minuto: int = 0
) -> datetime:
    return datetime(anio, mes, dia, hora, minuto, tzinfo=config.zona_horaria)


def _cita(
    config: ConfigNegocio,
    inicio: datetime,
    duracion_min: int = 30,
    estado: str = "confirmada",
) -> Cita:
    return Cita(
        id=1,
        chat_id=100,
        cliente_nombre="Cliente",
        servicio_id="corte",
        servicio_nombre="Corte clásico",
        precio_mxn=180,
        inicio=inicio,
        fin=inicio + timedelta(minutes=duracion_min),
        estado=estado,
    )


def test_huecos_con_descanso_mediodia(config_ejemplo: ConfigNegocio) -> None:
    # Martes 2026-05-05, consultado desde el lunes 2026-05-04 a las 08:00
    ahora = _dt(config_ejemplo, 2026, 5, 4, 8, 0)
    servicio = config_ejemplo.obtener_servicio("corte")
    assert servicio is not None

    huecos = calcular_huecos_libres(
        config_ejemplo, servicio, date(2026, 5, 5), (), (), ahora
    )
    horas = [h.inicio.strftime("%H:%M") for h in huecos]
    assert horas == [
        "10:00", "10:30", "11:00", "11:30", "12:00", "12:30", "13:00", "13:30",
        "16:00", "16:30", "17:00", "17:30", "18:00", "18:30", "19:00", "19:30",
    ]


def test_cita_que_no_cabe_antes_del_descanso_ni_cierre(config_ejemplo: ConfigNegocio) -> None:
    # 'combo' dura 45 min con paso de 30 min: 13:30 (14:15) y 19:30 (20:15) no caben
    ahora = _dt(config_ejemplo, 2026, 5, 4, 8, 0)
    combo = config_ejemplo.obtener_servicio("combo")
    assert combo is not None

    huecos = calcular_huecos_libres(
        config_ejemplo, combo, date(2026, 5, 5), (), (), ahora
    )
    horas = [h.inicio.strftime("%H:%M") for h in huecos]
    assert "13:00" in horas
    assert "13:30" not in horas
    assert "19:00" in horas
    assert "19:30" not in horas


def test_domingo_y_festivo_sin_huecos(config_ejemplo: ConfigNegocio) -> None:
    ahora = _dt(config_ejemplo, 2026, 4, 30, 9, 0)
    servicio = config_ejemplo.obtener_servicio("corte")
    assert servicio is not None

    # Viernes 2026-05-01 es festivo en negocio.ejemplo.json
    assert calcular_huecos_libres(config_ejemplo, servicio, date(2026, 5, 1), (), (), ahora) == []
    # Domingo 2026-05-03 está cerrado
    assert calcular_huecos_libres(config_ejemplo, servicio, date(2026, 5, 3), (), (), ahora) == []
    # Viernes 2027-01-01 también está en la lista de festivos 2027
    ahora_dic_2026 = _dt(config_ejemplo, 2026, 12, 28, 9, 0)
    assert (
        calcular_huecos_libres(config_ejemplo, servicio, date(2027, 1, 1), (), (), ahora_dic_2026)
        == []
    )


def test_antelacion_minima_y_horizonte_maximo(config_ejemplo: ConfigNegocio) -> None:
    # Martes 2026-05-05 10:15 + 60 min de antelación -> límite 11:15 -> primer hueco 11:30
    ahora = _dt(config_ejemplo, 2026, 5, 5, 10, 15)
    servicio = config_ejemplo.obtener_servicio("corte")
    assert servicio is not None

    huecos_hoy = calcular_huecos_libres(
        config_ejemplo, servicio, date(2026, 5, 5), (), (), ahora
    )
    assert huecos_hoy[0].inicio.strftime("%H:%M") == "11:30"

    # Día pasado -> sin huecos
    assert calcular_huecos_libres(config_ejemplo, servicio, date(2026, 5, 4), (), (), ahora) == []
    # Día +14 (2026-05-19, martes) -> sí hay huecos
    assert calcular_huecos_libres(config_ejemplo, servicio, date(2026, 5, 19), (), (), ahora)
    # Día +15 (2026-05-20) -> fuera de horizonte
    assert calcular_huecos_libres(config_ejemplo, servicio, date(2026, 5, 20), (), (), ahora) == []


def test_citas_existentes_y_bloqueos_descuentan_huecos(config_ejemplo: ConfigNegocio) -> None:
    ahora = _dt(config_ejemplo, 2026, 5, 4, 8, 0)
    combo = config_ejemplo.obtener_servicio("combo")
    assert combo is not None

    citas = [
        _cita(config_ejemplo, _dt(config_ejemplo, 2026, 5, 5, 10, 30), 30, estado="confirmada"),
        # Una cita cancelada NO debe bloquear el hueco de las 11:30
        _cita(config_ejemplo, _dt(config_ejemplo, 2026, 5, 5, 11, 30), 30, estado="cancelada"),
    ]
    bloqueos = [
        Bloqueo(
            id=1,
            inicio=_dt(config_ejemplo, 2026, 5, 5, 16, 0),
            fin=_dt(config_ejemplo, 2026, 5, 5, 17, 0),
            motivo="Mantenimiento",
        )
    ]

    huecos = calcular_huecos_libres(
        config_ejemplo, combo, date(2026, 5, 5), citas, bloqueos, ahora
    )
    horas = [h.inicio.strftime("%H:%M") for h in huecos]
    # Combo a las 10:00 (10:00-10:45) se solapa con la cita de 10:30-11:00
    assert "10:00" not in horas
    assert "10:30" not in horas
    assert "11:00" in horas
    assert "11:30" in horas
    # Bloqueo 16:00-17:00 elimina 16:00 y 16:30, deja libre 17:00
    assert "16:00" not in horas
    assert "16:30" not in horas
    assert "17:00" in horas


def test_dias_con_huecos_omite_festivos_y_domingos(config_ejemplo: ConfigNegocio) -> None:
    ahora = _dt(config_ejemplo, 2026, 4, 30, 21, 0)  # Jueves ya cerrado
    servicio = config_ejemplo.obtener_servicio("corte")
    assert servicio is not None

    fechas = dias_con_huecos(config_ejemplo, servicio, (), (), ahora)
    assert date(2026, 4, 30) not in fechas  # Ya pasó la hora de cierre
    assert date(2026, 5, 1) not in fechas  # Festivo
    assert date(2026, 5, 2) in fechas  # Sábado abierto
    assert date(2026, 5, 3) not in fechas  # Domingo cerrado


def test_cancelacion_dentro_y_fuera_de_plazo(config_ejemplo: ConfigNegocio) -> None:
    inicio_cita = _dt(config_ejemplo, 2026, 5, 5, 16, 0)
    cita = _cita(config_ejemplo, inicio_cita)

    # Exactamente 3 horas antes -> permitido
    assert puede_cancelar_cliente(cita, config_ejemplo, _dt(config_ejemplo, 2026, 5, 5, 13, 0))
    # 2h 59m antes -> fuera de plazo
    assert not puede_cancelar_cliente(cita, config_ejemplo, _dt(config_ejemplo, 2026, 5, 5, 13, 1))
    # Ya cancelada -> False
    cita_cancelada = _cita(config_ejemplo, inicio_cita, estado="cancelada")
    assert not puede_cancelar_cliente(
        cita_cancelada, config_ejemplo, _dt(config_ejemplo, 2026, 5, 4, 10, 0)
    )
