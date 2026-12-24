# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Cliente HTTP para la API de Bots de Telegram usando solo urllib."""

from __future__ import annotations

import json
import logging
import re
import time
import traceback
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any, Protocol

logger = logging.getLogger(__name__)

MAX_BYTES_CALLBACK = 64
_PATRON_TOKEN_URL = re.compile(r"bot\d+:[A-Za-z0-9_-]+")


def enmascarar_token(texto: str, token: str = "") -> str:
    """Reemplaza el token de Telegram por una marca segura en textos y trazas."""
    resultado = texto
    if token:
        resultado = resultado.replace(token, "***")
    return _PATRON_TOKEN_URL.sub("bot***", resultado)


class FiltroEnmascararToken(logging.Filter):
    """Filtro de logging que impide que un token de Telegram aparezca en los registros."""

    def __init__(self, token: str = "") -> None:
        super().__init__()
        self._token = token

    def _enmascarar_arg(self, valor: Any) -> Any:
        if isinstance(valor, str):
            return enmascarar_token(valor, self._token)
        if isinstance(valor, BaseException):
            return enmascarar_token(str(valor), self._token)
        return valor

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = enmascarar_token(record.msg, self._token)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(self._enmascarar_arg(arg) for arg in record.args)
            elif isinstance(record.args, dict):
                record.args = {k: self._enmascarar_arg(v) for k, v in record.args.items()}
        if (
            record.exc_info
            and isinstance(record.exc_info, tuple)
            and record.exc_info[0] is not None
        ):
            texto_exc = "".join(traceback.format_exception(*record.exc_info)).rstrip("\n")
            record.exc_text = enmascarar_token(texto_exc, self._token)
            record.exc_info = None
        elif record.exc_text:
            record.exc_text = enmascarar_token(record.exc_text, self._token)
        if isinstance(record.stack_info, str):
            record.stack_info = enmascarar_token(record.stack_info, self._token)
        return True


class ErrorTelegram(RuntimeError):
    """Error devuelto por la API de Telegram o por la capa de red (con token enmascarado)."""

    def __init__(
        self,
        mensaje: str,
        *,
        metodo: str = "",
        codigo_http: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(enmascarar_token(mensaje))
        self.metodo = metodo
        self.codigo_http = codigo_http
        self.retry_after = retry_after


def boton(texto: str, callback_data: str) -> dict[str, str]:
    """Crea un botón de teclado en línea validando el límite de 64 bytes de Telegram."""
    if len(callback_data.encode("utf-8")) > MAX_BYTES_CALLBACK:
        raise ValueError(
            f"callback_data supera el límite de {MAX_BYTES_CALLBACK} bytes: {callback_data!r}"
        )
    return {"text": texto, "callback_data": callback_data}


class ProtocoloTelegram(Protocol):
    """Interfaz mínima del cliente de Telegram (inyectable en pruebas)."""

    def obtener_actualizaciones(
        self, offset: int | None = None, timeout: int = 30
    ) -> list[dict[str, Any]]: ...

    def enviar_mensaje(
        self,
        chat_id: int,
        texto: str,
        teclado: list[list[dict[str, str]]] | None = None,
        parse_mode: str = "HTML",
    ) -> dict[str, Any]: ...

    def editar_mensaje(
        self,
        chat_id: int,
        message_id: int,
        texto: str,
        teclado: list[list[dict[str, str]]] | None = None,
        parse_mode: str = "HTML",
    ) -> dict[str, Any]: ...

    def responder_callback(
        self,
        callback_query_id: str,
        texto: str | None = None,
        alerta: bool = False,
    ) -> dict[str, Any]: ...


class ClienteTelegramHTTP:
    """Cliente de la Bot API de Telegram basado en urllib con reintentos y respeto de 429."""

    def __init__(
        self,
        token: str,
        *,
        base_url: str = "https://api.telegram.org",
        timeout_http: float = 15.0,
        max_reintentos: int = 3,
        espera_base: float = 1.0,
        abrir_url: Callable[..., Any] | None = None,
        dormir: Callable[[float], None] | None = None,
    ) -> None:
        if not token or not token.strip():
            raise ValueError("El token de Telegram no puede estar vacío.")
        self._token = token.strip()
        self._base_url = base_url.rstrip("/")
        self._timeout_http = timeout_http
        self._max_reintentos = max(0, max_reintentos)
        self._espera_base = max(0.0, espera_base)
        self._abrir_url = abrir_url or urllib.request.urlopen
        self._dormir = dormir or time.sleep

    def __repr__(self) -> str:
        return f"ClienteTelegramHTTP(base_url={self._base_url!r}, token='***')"

    def _enmascarar(self, texto: str) -> str:
        return enmascarar_token(texto, self._token)

    def _extraer_retry_after(self, cuerpo: dict[str, Any] | None) -> float:
        if isinstance(cuerpo, dict):
            parametros = cuerpo.get("parameters")
            if isinstance(parametros, dict):
                valor = parametros.get("retry_after")
                if isinstance(valor, (int, float)) and valor >= 0:
                    return float(valor)
        return 5.0

    def _llamar(
        self,
        metodo: str,
        parametros: dict[str, Any],
        *,
        timeout: float | None = None,
    ) -> Any:
        url = f"{self._base_url}/bot{self._token}/{metodo}"
        datos = json.dumps(parametros, ensure_ascii=False).encode("utf-8")
        timeout_efectivo = timeout if timeout is not None else self._timeout_http

        for intento in range(self._max_reintentos + 1):
            solicitud = urllib.request.Request(
                url,
                data=datos,
                headers={"Content-Type": "application/json; charset=utf-8"},
                method="POST",
            )
            try:
                with self._abrir_url(solicitud, timeout=timeout_efectivo) as respuesta:
                    cuerpo_bytes = respuesta.read()
            except urllib.error.HTTPError as exc:
                codigo = exc.code
                cuerpo_json: dict[str, Any] | None = None
                descripcion = self._enmascarar(str(exc))
                try:
                    raw = exc.read()
                    if raw:
                        cuerpo_json = json.loads(raw.decode("utf-8", errors="replace"))
                        if isinstance(cuerpo_json, dict) and cuerpo_json.get("description"):
                            descripcion = self._enmascarar(str(cuerpo_json["description"]))
                except Exception:
                    pass

                if codigo == 429:
                    espera = self._extraer_retry_after(cuerpo_json)
                    if intento < self._max_reintentos:
                        logger.warning(
                            "Telegram respondió 429 en %s; esperando %.1fs antes de reintentar.",
                            metodo,
                            espera,
                        )
                        self._dormir(espera)
                        continue
                    raise ErrorTelegram(
                        f"Límite de peticiones (429) en {metodo}: {descripcion}",
                        metodo=metodo,
                        codigo_http=429,
                        retry_after=espera,
                    ) from None

                if 500 <= codigo < 600 and intento < self._max_reintentos:
                    espera = self._espera_base * (2**intento)
                    logger.warning(
                        "Error HTTP %s en %s; reintentando en %.1fs.",
                        codigo,
                        metodo,
                        espera,
                    )
                    self._dormir(espera)
                    continue

                raise ErrorTelegram(
                    f"Error HTTP {codigo} en {metodo}: {descripcion}",
                    metodo=metodo,
                    codigo_http=codigo,
                ) from None

            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                detalle = self._enmascarar(str(exc))
                if intento < self._max_reintentos:
                    espera = self._espera_base * (2**intento)
                    logger.warning(
                        "Error de red en %s (%s); reintentando en %.1fs.",
                        metodo,
                        detalle,
                        espera,
                    )
                    self._dormir(espera)
                    continue
                raise ErrorTelegram(
                    f"Error de red en {metodo}: {detalle}",
                    metodo=metodo,
                ) from None

            try:
                cuerpo = json.loads(cuerpo_bytes.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ErrorTelegram(
                    f"Respuesta JSON inválida en {metodo}: {self._enmascarar(str(exc))}",
                    metodo=metodo,
                ) from None

            if not isinstance(cuerpo, dict):
                raise ErrorTelegram(f"Respuesta inesperada en {metodo}.", metodo=metodo)

            if cuerpo.get("ok"):
                return cuerpo.get("result")

            codigo_api = cuerpo.get("error_code")
            descripcion = self._enmascarar(str(cuerpo.get("description", "Error desconocido")))
            if codigo_api == 429 and intento < self._max_reintentos:
                espera = self._extraer_retry_after(cuerpo)
                logger.warning(
                    "Telegram devolvió 429 en cuerpo de %s; esperando %.1fs.",
                    metodo,
                    espera,
                )
                self._dormir(espera)
                continue

            raise ErrorTelegram(
                f"Error de Telegram en {metodo} ({codigo_api}): {descripcion}",
                metodo=metodo,
                codigo_http=int(codigo_api) if isinstance(codigo_api, int) else None,
            )

        raise ErrorTelegram(f"Se agotaron los reintentos en {metodo}.", metodo=metodo)

    def obtener_actualizaciones(
        self, offset: int | None = None, timeout: int = 30
    ) -> list[dict[str, Any]]:
        """Obtiene actualizaciones nuevas usando long polling con el offset indicado."""
        parametros: dict[str, Any] = {
            "timeout": timeout,
            "allowed_updates": ["message", "callback_query"],
        }
        if offset is not None:
            parametros["offset"] = offset
        resultado = self._llamar("getUpdates", parametros, timeout=float(timeout) + 10.0)
        return resultado if isinstance(resultado, list) else []

    def enviar_mensaje(
        self,
        chat_id: int,
        texto: str,
        teclado: list[list[dict[str, str]]] | None = None,
        parse_mode: str = "HTML",
    ) -> dict[str, Any]:
        """Envía un mensaje HTML con teclado en línea opcional."""
        parametros: dict[str, Any] = {
            "chat_id": chat_id,
            "text": texto,
            "parse_mode": parse_mode,
        }
        if teclado is not None:
            parametros["reply_markup"] = {"inline_keyboard": teclado}
        resultado = self._llamar("sendMessage", parametros)
        return resultado if isinstance(resultado, dict) else {}

    def editar_mensaje(
        self,
        chat_id: int,
        message_id: int,
        texto: str,
        teclado: list[list[dict[str, str]]] | None = None,
        parse_mode: str = "HTML",
    ) -> dict[str, Any]:
        """Actualiza el texto y teclado en línea de un mensaje existente."""
        parametros: dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": texto,
            "parse_mode": parse_mode,
        }
        if teclado is not None:
            parametros["reply_markup"] = {"inline_keyboard": teclado}
        resultado = self._llamar("editMessageText", parametros)
        return resultado if isinstance(resultado, dict) else {}

    def responder_callback(
        self,
        callback_query_id: str,
        texto: str | None = None,
        alerta: bool = False,
    ) -> dict[str, Any]:
        """Confirma la recepción de un callback_query para quitar el indicador de espera."""
        parametros: dict[str, Any] = {
            "callback_query_id": callback_query_id,
            "show_alert": alerta,
        }
        if texto:
            parametros["text"] = texto
        resultado = self._llamar("answerCallbackQuery", parametros)
        return resultado if isinstance(resultado, dict) else {}
