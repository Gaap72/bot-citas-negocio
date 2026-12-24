# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Fixtures compartidas y simulador en memoria de Telegram para las pruebas."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from citas.config import ConfigNegocio, cargar_configuracion

RUTA_EJEMPLO = Path(__file__).resolve().parent.parent / "negocio.ejemplo.json"


@dataclass
class TelegramFalso:
    """Implementación en memoria de ProtocoloTelegram para pruebas sin red."""

    actualizaciones_pendientes: list[list[dict[str, Any]]] = field(default_factory=list)
    llamadas_offset: list[int | None] = field(default_factory=list)
    mensajes_enviados: list[dict[str, Any]] = field(default_factory=list)
    mensajes_editados: list[dict[str, Any]] = field(default_factory=list)
    callbacks_respondidos: list[dict[str, Any]] = field(default_factory=list)

    def obtener_actualizaciones(
        self, offset: int | None = None, timeout: int = 30
    ) -> list[dict[str, Any]]:
        self.llamadas_offset.append(offset)
        if self.actualizaciones_pendientes:
            return self.actualizaciones_pendientes.pop(0)
        return []

    def enviar_mensaje(
        self,
        chat_id: int,
        texto: str,
        teclado: list[list[dict[str, str]]] | None = None,
        parse_mode: str = "HTML",
    ) -> dict[str, Any]:
        registro = {
            "chat_id": chat_id,
            "texto": texto,
            "teclado": teclado,
            "parse_mode": parse_mode,
        }
        self.mensajes_enviados.append(registro)
        return {"message_id": len(self.mensajes_enviados)}

    def editar_mensaje(
        self,
        chat_id: int,
        message_id: int,
        texto: str,
        teclado: list[list[dict[str, str]]] | None = None,
        parse_mode: str = "HTML",
    ) -> dict[str, Any]:
        registro = {
            "chat_id": chat_id,
            "message_id": message_id,
            "texto": texto,
            "teclado": teclado,
            "parse_mode": parse_mode,
        }
        self.mensajes_editados.append(registro)
        return {"message_id": message_id}

    def responder_callback(
        self,
        callback_query_id: str,
        texto: str | None = None,
        alerta: bool = False,
    ) -> dict[str, Any]:
        self.callbacks_respondidos.append(
            {"callback_query_id": callback_query_id, "texto": texto, "alerta": alerta}
        )
        return {"ok": True}

    def ultimo_para(self, chat_id: int) -> dict[str, Any]:
        """Devuelve el último mensaje enviado o editado para un chat dado."""
        todos = [
            m for m in (*self.mensajes_enviados, *self.mensajes_editados) if m["chat_id"] == chat_id
        ]
        assert todos, f"No hay mensajes registrados para el chat {chat_id}"
        return todos[-1]


def crear_update_mensaje(
    chat_id: int,
    texto: str,
    *,
    first_name: str = "Ana",
    last_name: str = "Pérez",
    update_id: int = 1,
) -> dict[str, Any]:
    return {
        "update_id": update_id,
        "message": {
            "message_id": 10,
            "chat": {"id": chat_id, "type": "private"},
            "from": {"id": chat_id, "first_name": first_name, "last_name": last_name},
            "text": texto,
        },
    }


def crear_update_callback(
    chat_id: int,
    data: str,
    *,
    first_name: str = "Ana",
    last_name: str = "Pérez",
    message_id: int = 10,
    callback_id: str = "cb-1",
    update_id: int = 2,
) -> dict[str, Any]:
    return {
        "update_id": update_id,
        "callback_query": {
            "id": callback_id,
            "from": {"id": chat_id, "first_name": first_name, "last_name": last_name},
            "message": {
                "message_id": message_id,
                "chat": {"id": chat_id, "type": "private"},
            },
            "data": data,
        },
    }


@pytest.fixture()
def config_ejemplo() -> ConfigNegocio:
    return cargar_configuracion(RUTA_EJEMPLO)
