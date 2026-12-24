# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Pruebas del cliente Telegram: offset, 429 retry_after, reintentos y ocultamiento de token."""

from __future__ import annotations

import io
import json
import logging
import urllib.error
from datetime import datetime
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from citas.almacen import AlmacenCitas
from citas.bot import BotCitas
from citas.config import ConfigNegocio
from citas.telegram import ClienteTelegramHTTP, ErrorTelegram, FiltroEnmascararToken
from tests.conftest import TelegramFalso, crear_update_mensaje


class _RespuestaHTTPFalsa:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._bytes = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._bytes

    def __enter__(self) -> _RespuestaHTTPFalsa:
        return self

    def __exit__(self, *_: object) -> None:
        return None


def test_offset_de_get_updates_avanza_correctamente(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    tz = config_ejemplo.zona_horaria
    ahora = datetime(2026, 5, 4, 9, 0, tzinfo=tz)
    tg = TelegramFalso(
        actualizaciones_pendientes=[
            [
                crear_update_mensaje(101, "/start", update_id=50),
                crear_update_mensaje(101, "/start", update_id=52),
            ],
            [],
            [crear_update_mensaje(101, "/start", update_id=55)],
        ]
    )

    with AlmacenCitas(tmp_path / "offset.db", tz) as almacen:
        bot = BotCitas(config_ejemplo, almacen, tg, reloj=lambda: ahora)
        offset = bot.procesar_lote(offset=None)
        assert offset == 53
        offset = bot.procesar_lote(offset=offset)
        assert offset == 53
        offset = bot.procesar_lote(offset=offset)
        assert offset == 56

    assert tg.llamadas_offset == [None, 53, 53]


def test_http_429_respeta_retry_after_y_reintenta() -> None:
    token = "123456:TOKEN_SECRETO_PRUEBA"
    esperas: list[float] = []
    intentos = {"n": 0}

    def abrir_url(solicitud: Any, timeout: float = 10.0) -> _RespuestaHTTPFalsa:
        intentos["n"] += 1
        if intentos["n"] == 1:
            cuerpo = json.dumps(
                {
                    "ok": False,
                    "error_code": 429,
                    "description": "Too Many Requests: retry after 7",
                    "parameters": {"retry_after": 7},
                }
            ).encode("utf-8")
            raise urllib.error.HTTPError(
                solicitud.full_url,
                429,
                "Too Many Requests",
                Message(),
                io.BytesIO(cuerpo),
            )
        return _RespuestaHTTPFalsa({"ok": True, "result": {"message_id": 42}})

    cliente = ClienteTelegramHTTP(
        token,
        max_reintentos=2,
        abrir_url=abrir_url,
        dormir=esperas.append,
    )
    resultado = cliente.enviar_mensaje(101, "Hola")
    assert resultado == {"message_id": 42}
    assert esperas == [7.0]
    assert intentos["n"] == 2


def test_reintentos_error_red_y_token_nunca_aparece_en_logs_ni_errores(
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = "987654321:SECRETO_SUPER_PRIVADO_XYZ"
    esperas: list[float] = []

    def abrir_url_fallida(solicitud: Any, timeout: float = 10.0) -> Any:
        # Simulamos un error de red que incluye la URL completa con el token
        raise urllib.error.URLError(f"Fallo al conectar con {solicitud.full_url}")

    cliente = ClienteTelegramHTTP(
        token,
        max_reintentos=2,
        espera_base=0.5,
        abrir_url=abrir_url_fallida,
        dormir=esperas.append,
    )
    assert token not in repr(cliente)

    filtro = FiltroEnmascararToken(token)
    caplog.handler.addFilter(filtro)
    try:
        with caplog.at_level(logging.WARNING), pytest.raises(ErrorTelegram) as exc_info:
            cliente.enviar_mensaje(101, "Prueba")
    finally:
        caplog.handler.removeFilter(filtro)

    assert esperas == [0.5, 1.0]
    assert token not in str(exc_info.value)
    assert "bot***" in str(exc_info.value)
    assert caplog.text
    assert token not in caplog.text


def test_filtro_enmascara_token_en_tracebacks(caplog: pytest.LogCaptureFixture) -> None:
    token = "555111222:SECRETO_EN_TRACEBACK_ABC"
    url_secreta = f"https://api.telegram.org/bot{token}/getUpdates"
    logger_prueba = logging.getLogger("prueba_traceback_token")

    filtro = FiltroEnmascararToken(token)
    caplog.handler.addFilter(filtro)
    try:
        with caplog.at_level(logging.ERROR):
            try:
                raise RuntimeError(f"Fallo al consultar {url_secreta}")
            except RuntimeError:
                logger_prueba.exception("Error inesperado en %s", url_secreta)
    finally:
        caplog.handler.removeFilter(filtro)

    assert "RuntimeError" in caplog.text
    assert "bot***" in caplog.text
    assert token not in caplog.text
