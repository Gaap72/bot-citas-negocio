# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Lógica pura de agenda, cálculo de huecos libres y reglas de cancelación."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from citas.config import ConfigNegocio, Servicio

ESTADOS_CITA: frozenset[str] = frozenset({"confirmada", "cancelada", "completada"})

NOMBRES_DIAS_CORTOS: tuple[str, ...] = ("Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom")
NOMBRES_DIAS_LARGOS: tuple[str, ...] = (
    "Lunes",
    "Martes",
    "Miércoles",
    "Jueves",
    "Viernes",
    "Sábado",
    "Domingo",
)
NOMBRES_MESES_CORTOS: tuple[str, ...] = (
    "",
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)


@dataclass(frozen=True)
class Hueco:
    """Intervalo libre disponible para agendar un servicio."""

    inicio: datetime
    fin: datetime


@dataclass(frozen=True)
class Cita:
    """Cita agendada por un cliente."""

    id: int
    chat_id: int
    cliente_nombre: str
    servicio_id: str
    servicio_nombre: str
    precio_mxn: int
    inicio: datetime
    fin: datetime
    estado: str
    recordatorio_24h_enviado: bool = False
    recordatorio_2h_enviado: bool = False
    motivo_cancelacion: str | None = None
    creada_en: datetime | None = None


@dataclass(frozen=True)
class Bloqueo:
    """Bloqueo manual de horario creado por el dueño del negocio."""

    id: int
    inicio: datetime
    fin: datetime
    motivo: str = ""


def asegurar_zona(instante: datetime, zona: timezone) -> datetime:
    """Convierte un datetime a la zona del negocio (si no tiene zona, se asume la del negocio)."""
    if instante.tzinfo is None:
        return instante.replace(tzinfo=zona)
    return instante.astimezone(zona)


def se_solapan(inicio_a: datetime, fin_a: datetime, inicio_b: datetime, fin_b: datetime) -> bool:
    """Indica si dos intervalos semiabiertos [inicio, fin) se solapan."""
    return inicio_a < fin_b and fin_a > inicio_b


def calcular_huecos_libres(
    config: ConfigNegocio,
    servicio: Servicio,
    fecha: date,
    citas_existentes: Iterable[Cita],
    bloqueos: Iterable[Bloqueo],
    ahora: datetime,
) -> list[Hueco]:
    """Calcula los huecos libres para un servicio y fecha según las reglas del negocio."""
    ahora_local = asegurar_zona(ahora, config.zona_horaria)
    hoy = ahora_local.date()
    limite_superior = hoy + timedelta(days=config.dias_maximos_adelante)

    if fecha < hoy or fecha > limite_superior:
        return []
    if fecha in config.festivos:
        return []

    tramos = config.horario.get(fecha.weekday(), ())
    if not tramos:
        return []

    duracion = timedelta(minutes=servicio.duracion_min)
    paso = timedelta(minutes=config.intervalo_huecos_min)
    limite_antelacion = ahora_local + timedelta(minutes=config.antelacion_minima_min)

    intervalos_ocupados: list[tuple[datetime, datetime]] = []
    for cita in citas_existentes:
        if cita.estado == "confirmada":
            intervalos_ocupados.append(
                (
                    asegurar_zona(cita.inicio, config.zona_horaria),
                    asegurar_zona(cita.fin, config.zona_horaria),
                )
            )
    for bloqueo in bloqueos:
        intervalos_ocupados.append(
            (
                asegurar_zona(bloqueo.inicio, config.zona_horaria),
                asegurar_zona(bloqueo.fin, config.zona_horaria),
            )
        )

    huecos: list[Hueco] = []
    for tramo in tramos:
        cursor = datetime.combine(fecha, tramo.inicio, tzinfo=config.zona_horaria)
        fin_tramo = datetime.combine(fecha, tramo.fin, tzinfo=config.zona_horaria)

        while cursor + duracion <= fin_tramo:
            fin_hueco = cursor + duracion
            if cursor >= limite_antelacion:
                ocupado = any(
                    se_solapan(cursor, fin_hueco, o_ini, o_fin)
                    for o_ini, o_fin in intervalos_ocupados
                )
                if not ocupado:
                    huecos.append(Hueco(inicio=cursor, fin=fin_hueco))
            cursor += paso

    return huecos


def dias_con_huecos(
    config: ConfigNegocio,
    servicio: Servicio,
    citas_existentes: Iterable[Cita],
    bloqueos: Iterable[Bloqueo],
    ahora: datetime,
) -> list[date]:
    """Devuelve las fechas dentro del horizonte permitido que tienen al menos un hueco libre."""
    ahora_local = asegurar_zona(ahora, config.zona_horaria)
    hoy = ahora_local.date()
    citas_lista = list(citas_existentes)
    bloqueos_lista = list(bloqueos)

    disponibles: list[date] = []
    for desplazamiento in range(config.dias_maximos_adelante + 1):
        fecha = hoy + timedelta(days=desplazamiento)
        if calcular_huecos_libres(
            config, servicio, fecha, citas_lista, bloqueos_lista, ahora_local
        ):
            disponibles.append(fecha)
    return disponibles


def hueco_disponible(
    config: ConfigNegocio,
    servicio: Servicio,
    inicio: datetime,
    citas_existentes: Iterable[Cita],
    bloqueos: Iterable[Bloqueo],
    ahora: datetime,
) -> bool:
    """Verifica si una hora de inicio concreta corresponde a un hueco libre válido."""
    inicio_local = asegurar_zona(inicio, config.zona_horaria)
    huecos = calcular_huecos_libres(
        config=config,
        servicio=servicio,
        fecha=inicio_local.date(),
        citas_existentes=citas_existentes,
        bloqueos=bloqueos,
        ahora=ahora,
    )
    return any(h.inicio == inicio_local for h in huecos)


def puede_cancelar_cliente(cita: Cita, config: ConfigNegocio, ahora: datetime) -> bool:
    """Indica si el cliente aún está dentro del plazo permitido para cancelar su cita."""
    if cita.estado != "confirmada":
        return False
    ahora_local = asegurar_zona(ahora, config.zona_horaria)
    inicio_local = asegurar_zona(cita.inicio, config.zona_horaria)
    return (inicio_local - ahora_local) >= timedelta(hours=config.horas_minimas_cancelacion)


def formatear_fecha_corta(fecha: date) -> str:
    """Formatea una fecha como 'Mar 12 may'."""
    dia_sem = NOMBRES_DIAS_CORTOS[fecha.weekday()]
    mes = NOMBRES_MESES_CORTOS[fecha.month]
    return f"{dia_sem} {fecha.day} {mes}"


def formatear_fecha_larga(fecha: date) -> str:
    """Formatea una fecha como 'Martes 12 de may de 2026'."""
    dia_sem = NOMBRES_DIAS_LARGOS[fecha.weekday()]
    mes = NOMBRES_MESES_CORTOS[fecha.month]
    return f"{dia_sem} {fecha.day} {mes} {fecha.year}"


def formatear_horario_negocio(config: ConfigNegocio) -> str:
    """Construye un resumen legible del horario semanal del negocio."""
    lineas: list[str] = []
    for idx, nombre_dia in enumerate(NOMBRES_DIAS_LARGOS):
        tramos = config.horario.get(idx, ())
        if not tramos:
            lineas.append(f"• {nombre_dia}: Cerrado")
        else:
            partes = [f"{t.inicio.strftime('%H:%M')}–{t.fin.strftime('%H:%M')}" for t in tramos]
            lineas.append(f"• {nombre_dia}: {' y '.join(partes)}")
    return "\n".join(lineas)
