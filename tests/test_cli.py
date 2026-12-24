# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Pruebas de la interfaz de línea de comandos (--comprobar, errores y apagado limpio)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from citas.cli import main
from citas.telegram import ErrorTelegram
from tests.conftest import RUTA_EJEMPLO, crear_update_mensaje


def test_cli_comprobar_muestra_resumen_sin_telegram(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    codigo = main(["--comprobar", "--config", str(RUTA_EJEMPLO)])
    salida = capsys.readouterr()

    assert codigo == 0
    assert "Configuración válida: Barbería Ejemplo" in salida.out
    assert "Hoy (" in salida.out
    assert "Mañana (" in salida.out
    assert "Corte clásico" in salida.out


def test_cli_sin_token_falla_con_mensaje_claro(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    codigo = main(["--config", str(RUTA_EJEMPLO)])
    salida = capsys.readouterr()

    assert codigo == 1
    assert "TELEGRAM_BOT_TOKEN" in salida.err


@pytest.mark.parametrize("codigo_http", [401, 404])
def test_cli_sale_con_error_claro_ante_token_invalido(
    codigo_http: int,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    llamadas = {"n": 0}

    class _ClienteAuthFallida:
        def __init__(self, token: str) -> None:
            self.token = token

        def obtener_actualizaciones(
            self, offset: int | None = None, timeout: int = 30
        ) -> list[dict[str, Any]]:
            llamadas["n"] += 1
            raise ErrorTelegram(
                f"Error HTTP {codigo_http}", metodo="getUpdates", codigo_http=codigo_http
            )

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:TOKEN_PRUEBA_INVALIDO")
    monkeypatch.delenv("ADMIN_CHAT_ID", raising=False)
    monkeypatch.setattr("citas.cli.ClienteTelegramHTTP", _ClienteAuthFallida)

    codigo = main(["--config", str(RUTA_EJEMPLO), "--db", str(tmp_path / "auth.db")])
    salida = capsys.readouterr()

    assert codigo == 1
    assert llamadas["n"] == 1
    assert str(codigo_http) in salida.err
    assert "TELEGRAM_BOT_TOKEN" in salida.err


def test_cli_confirma_ultimo_offset_al_cerrar_con_ctrl_c(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    llamadas: list[tuple[int | None, int]] = []

    class _ClientePollingCorto:
        def __init__(self, token: str) -> None:
            self.token = token

        def obtener_actualizaciones(
            self, offset: int | None = None, timeout: int = 30
        ) -> list[dict[str, Any]]:
            llamadas.append((offset, timeout))
            if len(llamadas) == 1:
                return [crear_update_mensaje(101, "/start", update_id=41)]
            if len(llamadas) == 2:
                raise KeyboardInterrupt
            return []

        def enviar_mensaje(
            self,
            chat_id: int,
            texto: str,
            teclado: list[list[dict[str, str]]] | None = None,
            parse_mode: str = "HTML",
        ) -> dict[str, Any]:
            return {"message_id": 1}

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:TOKEN_PRUEBA_VALIDO")
    monkeypatch.delenv("ADMIN_CHAT_ID", raising=False)
    monkeypatch.setattr("citas.cli.ClienteTelegramHTTP", _ClientePollingCorto)

    codigo = main(["--config", str(RUTA_EJEMPLO), "--db", str(tmp_path / "cierre.db")])

    assert codigo == 0
    assert llamadas == [(None, 25), (42, 25), (42, 0)]
