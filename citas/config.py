# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Carga y validación de la configuración del negocio."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, time, timedelta, timezone
from pathlib import Path
from typing import Any

DIAS_SEMANA: tuple[str, ...] = (
    "lunes",
    "martes",
    "miercoles",
    "jueves",
    "viernes",
    "sabado",
    "domingo",
)

DIAS_SEMANA_INDICE: dict[str, int] = {nombre: idx for idx, nombre in enumerate(DIAS_SEMANA)}

_PATRON_DESFASE = re.compile(r"^([+-])(\d{2}):(\d{2})$")
_PATRON_HORA = re.compile(r"^(\d{2}):(\d{2})$")
_PATRON_ID_SERVICIO = re.compile(r"^[a-zA-Z0-9_-]{1,16}$")


class ErrorConfiguracion(ValueError):
    """Error de validación al cargar la configuración del negocio."""


@dataclass(frozen=True)
class TramoHorario:
    """Intervalo de atención en un día (inicio incluido, fin excluido)."""

    inicio: time
    fin: time


@dataclass(frozen=True)
class Servicio:
    """Servicio ofrecido por el negocio."""

    id: str
    nombre: str
    duracion_min: int
    precio_mxn: int


@dataclass(frozen=True)
class ConfigNegocio:
    """Configuración validada del negocio."""

    nombre: str
    direccion: str
    desfase_utc: str
    zona_horaria: timezone
    horario: dict[int, tuple[TramoHorario, ...]]
    festivos: frozenset[date]
    servicios: tuple[Servicio, ...]
    intervalo_huecos_min: int
    antelacion_minima_min: int
    dias_maximos_adelante: int
    horas_minimas_cancelacion: int

    def obtener_servicio(self, servicio_id: str) -> Servicio | None:
        """Devuelve el servicio con el identificador dado o None si no existe."""
        for servicio in self.servicios:
            if servicio.id == servicio_id:
                return servicio
        return None


def parsear_desfase_utc(desfase: str) -> timezone:
    """Convierte un desfase fijo tipo '-06:00' en un objeto datetime.timezone."""
    if not isinstance(desfase, str):
        raise ErrorConfiguracion("El campo 'desfase_utc' debe ser una cadena como '-06:00'.")
    coincidencia = _PATRON_DESFASE.match(desfase.strip())
    if not coincidencia:
        raise ErrorConfiguracion(
            f"Desfase UTC inválido '{desfase}'. Usa el formato ±HH:MM, por ejemplo '-06:00'."
        )
    signo, horas_str, minutos_str = coincidencia.groups()
    horas = int(horas_str)
    minutos = int(minutos_str)
    if minutos > 59 or horas > 14:
        raise ErrorConfiguracion(f"Desfase UTC fuera de rango: '{desfase}'.")
    total_minutos = horas * 60 + minutos
    if signo == "-":
        total_minutos = -total_minutos
    if total_minutos < -12 * 60 or total_minutos > 14 * 60:
        raise ErrorConfiguracion(f"Desfase UTC fuera de rango (-12:00 a +14:00): '{desfase}'.")
    return timezone(timedelta(minutes=total_minutos), name=f"UTC{desfase.strip()}")


def parsear_hora(texto: str, contexto: str) -> time:
    """Convierte una hora 'HH:MM' en datetime.time."""
    if not isinstance(texto, str):
        raise ErrorConfiguracion(f"La hora en {contexto} debe ser una cadena 'HH:MM'.")
    coincidencia = _PATRON_HORA.match(texto.strip())
    if not coincidencia:
        raise ErrorConfiguracion(f"Formato de hora inválido en {contexto}: '{texto}'. Usa HH:MM.")
    hora, minuto = int(coincidencia.group(1)), int(coincidencia.group(2))
    if not (0 <= hora <= 23 and 0 <= minuto <= 59):
        raise ErrorConfiguracion(f"Hora fuera de rango en {contexto}: '{texto}'.")
    return time(hour=hora, minute=minuto)


def _entero_valido(valor: Any, campo: str, minimo: int) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise ErrorConfiguracion(f"El campo '{campo}' debe ser un número entero.")
    if valor < minimo:
        raise ErrorConfiguracion(f"El campo '{campo}' debe ser al menos {minimo}.")
    return valor


def _texto_obligatorio(valor: Any, campo: str) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise ErrorConfiguracion(f"El campo '{campo}' es obligatorio y debe ser texto no vacío.")
    return valor.strip()


def validar_configuracion(datos: dict[str, Any]) -> ConfigNegocio:
    """Valida un diccionario de configuración y construye ConfigNegocio."""
    if not isinstance(datos, dict):
        raise ErrorConfiguracion("La configuración debe ser un objeto JSON.")

    nombre = _texto_obligatorio(datos.get("nombre"), "nombre")
    direccion = _texto_obligatorio(datos.get("direccion"), "direccion")
    desfase_raw = _texto_obligatorio(datos.get("desfase_utc"), "desfase_utc")
    zona_horaria = parsear_desfase_utc(desfase_raw)

    horario_raw = datos.get("horario")
    if not isinstance(horario_raw, dict):
        raise ErrorConfiguracion("El campo 'horario' debe ser un objeto con los días de la semana.")

    claves_desconocidas = set(horario_raw.keys()) - set(DIAS_SEMANA)
    if claves_desconocidas:
        lista = ", ".join(sorted(claves_desconocidas))
        raise ErrorConfiguracion(f"Días desconocidos en 'horario': {lista}.")

    claves_faltantes = [dia for dia in DIAS_SEMANA if dia not in horario_raw]
    if claves_faltantes:
        raise ErrorConfiguracion(
            f"Faltan días en 'horario': {', '.join(claves_faltantes)}."
        )

    horario: dict[int, tuple[TramoHorario, ...]] = {}
    for dia in DIAS_SEMANA:
        tramos_raw = horario_raw[dia]
        if not isinstance(tramos_raw, list):
            raise ErrorConfiguracion(f"El horario de '{dia}' debe ser una lista de tramos.")
        tramos: list[TramoHorario] = []
        for idx, tramo_raw in enumerate(tramos_raw):
            contexto = f"horario.{dia}[{idx}]"
            if not isinstance(tramo_raw, dict):
                raise ErrorConfiguracion(f"Cada tramo en {contexto} debe ser un objeto.")
            inicio = parsear_hora(tramo_raw.get("inicio"), f"{contexto}.inicio")
            fin = parsear_hora(tramo_raw.get("fin"), f"{contexto}.fin")
            if inicio >= fin:
                raise ErrorConfiguracion(
                    f"En {contexto}, 'inicio' ({inicio.strftime('%H:%M')}) "
                    f"debe ser anterior a 'fin' ({fin.strftime('%H:%M')})."
                )
            tramos.append(TramoHorario(inicio=inicio, fin=fin))

        tramos.sort(key=lambda t: t.inicio)
        for anterior, siguiente in zip(tramos, tramos[1:], strict=False):
            if anterior.fin > siguiente.inicio:
                raise ErrorConfiguracion(
                    f"Los tramos de '{dia}' se solapan entre "
                    f"{anterior.inicio.strftime('%H:%M')}-{anterior.fin.strftime('%H:%M')} y "
                    f"{siguiente.inicio.strftime('%H:%M')}-{siguiente.fin.strftime('%H:%M')}."
                )
        horario[DIAS_SEMANA_INDICE[dia]] = tuple(tramos)

    festivos_raw = datos.get("festivos", [])
    if not isinstance(festivos_raw, list):
        raise ErrorConfiguracion("El campo 'festivos' debe ser una lista de fechas AAAA-MM-DD.")
    festivos: set[date] = set()
    for valor_fecha in festivos_raw:
        if not isinstance(valor_fecha, str):
            raise ErrorConfiguracion("Cada festivo debe ser una cadena 'AAAA-MM-DD'.")
        try:
            festivos.add(date.fromisoformat(valor_fecha.strip()))
        except ValueError as exc:
            raise ErrorConfiguracion(
                f"Fecha festiva inválida: '{valor_fecha}'. Usa AAAA-MM-DD."
            ) from exc

    servicios_raw = datos.get("servicios")
    if not isinstance(servicios_raw, list) or not servicios_raw:
        raise ErrorConfiguracion("Debe haber al menos un servicio en 'servicios'.")

    servicios: list[Servicio] = []
    ids_vistos: set[str] = set()
    for idx, srv_raw in enumerate(servicios_raw):
        contexto = f"servicios[{idx}]"
        if not isinstance(srv_raw, dict):
            raise ErrorConfiguracion(f"Cada servicio en {contexto} debe ser un objeto.")
        srv_id = _texto_obligatorio(srv_raw.get("id"), f"{contexto}.id")
        if not _PATRON_ID_SERVICIO.match(srv_id):
            raise ErrorConfiguracion(
                f"El identificador '{srv_id}' en {contexto}.id debe tener entre 1 y 16 "
                "caracteres alfanuméricos, '_' o '-'."
            )
        if srv_id in ids_vistos:
            raise ErrorConfiguracion(f"Identificador de servicio duplicado: '{srv_id}'.")
        ids_vistos.add(srv_id)

        srv_nombre = _texto_obligatorio(srv_raw.get("nombre"), f"{contexto}.nombre")
        duracion = _entero_valido(srv_raw.get("duracion_min"), f"{contexto}.duracion_min", 1)
        precio = _entero_valido(srv_raw.get("precio_mxn"), f"{contexto}.precio_mxn", 0)
        servicios.append(
            Servicio(id=srv_id, nombre=srv_nombre, duracion_min=duracion, precio_mxn=precio)
        )

    intervalo_huecos_min = _entero_valido(
        datos.get("intervalo_huecos_min"), "intervalo_huecos_min", 1
    )
    antelacion_minima_min = _entero_valido(
        datos.get("antelacion_minima_min"), "antelacion_minima_min", 0
    )
    dias_maximos_adelante = _entero_valido(
        datos.get("dias_maximos_adelante"), "dias_maximos_adelante", 1
    )
    horas_minimas_cancelacion = _entero_valido(
        datos.get("horas_minimas_cancelacion"), "horas_minimas_cancelacion", 0
    )

    return ConfigNegocio(
        nombre=nombre,
        direccion=direccion,
        desfase_utc=desfase_raw,
        zona_horaria=zona_horaria,
        horario=horario,
        festivos=frozenset(festivos),
        servicios=tuple(servicios),
        intervalo_huecos_min=intervalo_huecos_min,
        antelacion_minima_min=antelacion_minima_min,
        dias_maximos_adelante=dias_maximos_adelante,
        horas_minimas_cancelacion=horas_minimas_cancelacion,
    )


def cargar_configuracion(ruta: str | Path) -> ConfigNegocio:
    """Lee un archivo JSON desde disco y valida la configuración del negocio."""
    ruta_path = Path(ruta)
    if not ruta_path.is_file():
        raise ErrorConfiguracion(f"No se encontró el archivo de configuración: {ruta_path}")
    try:
        contenido = ruta_path.read_text(encoding="utf-8")
        datos = json.loads(contenido)
    except json.JSONDecodeError as exc:
        raise ErrorConfiguracion(
            f"El archivo '{ruta_path}' no contiene JSON válido: {exc}"
        ) from exc
    except OSError as exc:
        raise ErrorConfiguracion(f"No se pudo leer '{ruta_path}': {exc}") from exc
    return validar_configuracion(datos)
