# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Pruebas de carga y validación de configuración."""

from __future__ import annotations

import copy
import json
from datetime import timedelta
from pathlib import Path

import pytest

from citas.config import ErrorConfiguracion, cargar_configuracion, validar_configuracion
from tests.conftest import RUTA_EJEMPLO


def _datos_base() -> dict:
    return json.loads(RUTA_EJEMPLO.read_text(encoding="utf-8"))


def test_cargar_negocio_ejemplo() -> None:
    config = cargar_configuracion(RUTA_EJEMPLO)
    assert config.nombre == "Barbería Ejemplo"
    assert config.desfase_utc == "-06:00"
    assert config.zona_horaria.utcoffset(None) == timedelta(hours=-6)
    assert len(config.horario[0]) == 2  # lunes con descanso
    assert config.horario[6] == ()  # domingo cerrado
    assert len(config.servicios) == 4
    assert config.obtener_servicio("combo") is not None


@pytest.mark.parametrize("desfase", ["UTC-6", "-6:00", "+25:00", "-06:75", ""])
def test_desfase_utc_invalido(desfase: str) -> None:
    datos = _datos_base()
    datos["desfase_utc"] = desfase
    with pytest.raises(ErrorConfiguracion):
        validar_configuracion(datos)


def test_tramo_horario_invertido_falla() -> None:
    datos = _datos_base()
    datos["horario"]["lunes"] = [{"inicio": "14:00", "fin": "10:00"}]
    with pytest.raises(ErrorConfiguracion, match="anterior"):
        validar_configuracion(datos)


def test_tramos_solapados_fallan() -> None:
    datos = _datos_base()
    datos["horario"]["lunes"] = [
        {"inicio": "10:00", "fin": "14:00"},
        {"inicio": "13:30", "fin": "18:00"},
    ]
    with pytest.raises(ErrorConfiguracion, match="solapan"):
        validar_configuracion(datos)


def test_dia_faltante_en_horario_falla() -> None:
    datos = _datos_base()
    del datos["horario"]["domingo"]
    with pytest.raises(ErrorConfiguracion, match="Faltan días"):
        validar_configuracion(datos)


def test_festivo_invalido_falla() -> None:
    datos = _datos_base()
    datos["festivos"] = ["2026-02-30"]
    with pytest.raises(ErrorConfiguracion, match="festiva"):
        validar_configuracion(datos)


def test_servicio_duplicado_o_id_largo_falla() -> None:
    datos = _datos_base()
    datos["servicios"].append(copy.deepcopy(datos["servicios"][0]))
    with pytest.raises(ErrorConfiguracion, match="duplicado"):
        validar_configuracion(datos)

    datos2 = _datos_base()
    datos2["servicios"][0]["id"] = "id_demasiado_largo_para_callback"
    with pytest.raises(ErrorConfiguracion):
        validar_configuracion(datos2)


def test_archivo_inexistente_falla(tmp_path: Path) -> None:
    with pytest.raises(ErrorConfiguracion, match="No se encontró"):
        cargar_configuracion(tmp_path / "no_existe.json")
