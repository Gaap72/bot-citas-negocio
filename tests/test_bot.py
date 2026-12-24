# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Pruebas de conversación del bot, seguridad de callbacks, escapado HTML y comandos del dueño."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from citas.almacen import AlmacenCitas
from citas.bot import BotCitas
from citas.config import ConfigNegocio
from citas.telegram import MAX_BYTES_CALLBACK
from tests.conftest import TelegramFalso, crear_update_callback, crear_update_mensaje


def _extraer_callbacks(teclado: list[list[dict[str, str]]] | None) -> list[str]:
    if not teclado:
        return []
    return [btn["callback_data"] for fila in teclado for btn in fila]


def test_flujo_completo_agendar_y_aviso_dueno(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    tz = config_ejemplo.zona_horaria
    ahora = datetime(2026, 5, 4, 9, 0, tzinfo=tz)  # Lunes 4 may
    tg = TelegramFalso()
    admin_id = 999
    cliente_id = 101

    with AlmacenCitas(tmp_path / "bot.db", tz) as almacen:
        bot = BotCitas(config_ejemplo, almacen, tg, admin_chat_id=admin_id, reloj=lambda: ahora)

        # /start
        bot.procesar_actualizacion(crear_update_mensaje(cliente_id, "/start"))
        msg_inicio = tg.ultimo_para(cliente_id)
        assert "Barbería Ejemplo" in msg_inicio["texto"]
        assert "m:ag" in _extraer_callbacks(msg_inicio["teclado"])

        # Paso 1: servicios
        bot.procesar_actualizacion(crear_update_callback(cliente_id, "m:ag"))
        cbs_servicios = _extraer_callbacks(tg.ultimo_para(cliente_id)["teclado"])
        assert "s:corte" in cbs_servicios
        assert all(len(c.encode("utf-8")) <= MAX_BYTES_CALLBACK for c in cbs_servicios)

        # Paso 2: días
        bot.procesar_actualizacion(crear_update_callback(cliente_id, "s:corte"))
        cbs_dias = _extraer_callbacks(tg.ultimo_para(cliente_id)["teclado"])
        assert "d:corte:20260505" in cbs_dias
        assert all(len(c.encode("utf-8")) <= MAX_BYTES_CALLBACK for c in cbs_dias)

        # Paso 3: horas
        bot.procesar_actualizacion(crear_update_callback(cliente_id, "d:corte:20260505"))
        cbs_horas = _extraer_callbacks(tg.ultimo_para(cliente_id)["teclado"])
        assert "h:corte:20260505:1000" in cbs_horas
        assert all(len(c.encode("utf-8")) <= MAX_BYTES_CALLBACK for c in cbs_horas)

        # Paso 4: resumen de confirmación
        bot.procesar_actualizacion(crear_update_callback(cliente_id, "h:corte:20260505:1000"))
        resumen = tg.ultimo_para(cliente_id)
        assert "$180 MXN" in resumen["texto"]
        assert "c:corte:20260505:1000" in _extraer_callbacks(resumen["teclado"])

        # Confirmación
        bot.procesar_actualizacion(crear_update_callback(cliente_id, "c:corte:20260505:1000"))
        confirmacion = tg.ultimo_para(cliente_id)
        assert "Cita confirmada" in confirmacion["texto"]

        citas = almacen.listar_citas_futuras_cliente(cliente_id, ahora)
        assert len(citas) == 1
        assert citas[0].servicio_id == "corte"

        # Aviso enviado al dueño
        aviso = tg.ultimo_para(admin_id)
        assert "Nueva cita" in aviso["texto"]
        assert "Ana Pérez" in aviso["texto"]


def test_hueco_ocupado_entre_elegir_y_confirmar(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    tz = config_ejemplo.zona_horaria
    ahora = datetime(2026, 5, 4, 9, 0, tzinfo=tz)
    tg = TelegramFalso()

    with AlmacenCitas(tmp_path / "carrera.db", tz) as almacen:
        bot = BotCitas(config_ejemplo, almacen, tg, admin_chat_id=999, reloj=lambda: ahora)

        # Cliente 1 y Cliente 2 ven el resumen del mismo horario
        bot.procesar_actualizacion(crear_update_callback(101, "h:corte:20260505:1000"))
        bot.procesar_actualizacion(crear_update_callback(202, "h:corte:20260505:1000"))

        # Cliente 1 confirma primero
        bot.procesar_actualizacion(crear_update_callback(101, "c:corte:20260505:1000"))
        assert "Cita confirmada" in tg.ultimo_para(101)["texto"]

        # Cliente 2 intenta confirmar el mismo horario
        bot.procesar_actualizacion(crear_update_callback(202, "c:corte:20260505:1000"))
        assert "acaba de ocuparse" in tg.ultimo_para(202)["texto"]

        assert len(almacen.listar_citas_dia(datetime(2026, 5, 5).date())) == 1


def test_cancelacion_propia_en_plazo_fuera_plazo_y_cita_ajena(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    tz = config_ejemplo.zona_horaria
    reloj_actual = [datetime(2026, 5, 5, 10, 0, tzinfo=tz)]
    tg = TelegramFalso()
    admin_id = 999

    with AlmacenCitas(tmp_path / "cancel.db", tz) as almacen:
        bot = BotCitas(
            config_ejemplo, almacen, tg, admin_chat_id=admin_id, reloj=lambda: reloj_actual[0]
        )

        # Dos citas para el cliente 101: 12:00 (2h, fuera de plazo) y 16:00 (6h, en plazo)
        cita_cercana = almacen.crear_cita(
            chat_id=101,
            cliente_nombre="Ana",
            servicio_id="corte",
            servicio_nombre="Corte clásico",
            precio_mxn=180,
            inicio=datetime(2026, 5, 5, 12, 0, tzinfo=tz),
            fin=datetime(2026, 5, 5, 12, 30, tzinfo=tz),
            ahora=reloj_actual[0],
        )
        cita_lejana = almacen.crear_cita(
            chat_id=101,
            cliente_nombre="Ana",
            servicio_id="barba",
            servicio_nombre="Arreglo de barba",
            precio_mxn=130,
            inicio=datetime(2026, 5, 5, 16, 0, tzinfo=tz),
            fin=datetime(2026, 5, 5, 16, 30, tzinfo=tz),
            ahora=reloj_actual[0],
        )

        # Otro chat (202) intenta cancelar la cita del cliente 101
        bot.procesar_actualizacion(crear_update_callback(202, f"x:{cita_lejana.id}"))
        assert "No encontré esa cita" in tg.ultimo_para(202)["texto"]
        assert almacen.obtener_cita(cita_lejana.id).estado == "confirmada"  # type: ignore[union-attr]

        # Cliente 101 intenta cancelar la cita dentro de < 3h (aunque fuerce el callback)
        bot.procesar_actualizacion(crear_update_callback(101, f"x:{cita_cercana.id}"))
        assert "al menos 3 h" in tg.ultimo_para(101)["texto"]
        assert almacen.obtener_cita(cita_cercana.id).estado == "confirmada"  # type: ignore[union-attr]

        # Cliente 101 cancela la cita dentro del plazo permitido (>= 3h)
        bot.procesar_actualizacion(crear_update_callback(101, f"x:{cita_lejana.id}"))
        assert "cancelada correctamente" in tg.ultimo_para(101)["texto"]
        assert almacen.obtener_cita(cita_lejana.id).estado == "cancelada"  # type: ignore[union-attr]
        assert "Cita cancelada" in tg.ultimo_para(admin_id)["texto"]


def test_callbacks_manipulados_o_demasiado_largos(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    tz = config_ejemplo.zona_horaria
    ahora = datetime(2026, 5, 4, 9, 0, tzinfo=tz)
    tg = TelegramFalso()

    with AlmacenCitas(tmp_path / "invalid.db", tz) as almacen:
        bot = BotCitas(config_ejemplo, almacen, tg, reloj=lambda: ahora)

        casos = [
            "",
            "accion:desconocida",
            "s:servicio_falso",
            "d:corte:99999999",
            "c:corte:20260505:9999",
            "x:no_es_numero",
            "c:" + ("a" * 70),  # > 64 bytes
        ]
        for idx, data in enumerate(casos, start=1):
            bot.procesar_actualizacion(
                crear_update_callback(101, data, callback_id=f"cb-{idx}", update_id=idx)
            )
            assert "ya no es válida" in tg.ultimo_para(101)["texto"]


def test_comandos_dueno_y_restriccion_de_acceso(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    tz = config_ejemplo.zona_horaria
    ahora = datetime(2026, 5, 4, 9, 0, tzinfo=tz)  # Lunes 4 may
    tg = TelegramFalso()
    admin_id = 999
    cliente_id = 101

    with AlmacenCitas(tmp_path / "admin.db", tz) as almacen:
        bot = BotCitas(config_ejemplo, almacen, tg, admin_chat_id=admin_id, reloj=lambda: ahora)

        # Cliente normal intenta usar comandos del dueño
        for cmd in (
            "/hoy",
            "/manana",
            "/bloquear 2026-05-05 11:00 12:00 Comida",
            "/desbloquear 1",
            "/cancelar 1 Motivo",
        ):
            bot.procesar_actualizacion(crear_update_mensaje(cliente_id, cmd))
            assert tg.ultimo_para(cliente_id)["texto"] == "Comando no disponible."

        # Cliente agenda una cita para mañana (5 may)
        cita = almacen.crear_cita(
            chat_id=cliente_id,
            cliente_nombre="Carlos",
            servicio_id="corte",
            servicio_nombre="Corte clásico",
            precio_mxn=180,
            inicio=datetime(2026, 5, 5, 10, 0, tzinfo=tz),
            fin=datetime(2026, 5, 5, 10, 30, tzinfo=tz),
            ahora=ahora,
        )

        # Dueño consulta /hoy y /manana
        bot.procesar_actualizacion(crear_update_mensaje(admin_id, "/hoy"))
        assert "No hay citas agendadas" in tg.ultimo_para(admin_id)["texto"]

        bot.procesar_actualizacion(crear_update_mensaje(admin_id, "/manana"))
        assert "Carlos" in tg.ultimo_para(admin_id)["texto"]
        assert "10:00" in tg.ultimo_para(admin_id)["texto"]

        # Dueño bloquea y luego desbloquea
        bot.procesar_actualizacion(
            crear_update_mensaje(admin_id, "/bloquear 2026-05-05 12:00 13:00 Inventario")
        )
        assert "Bloqueo <b>#1</b> registrado" in tg.ultimo_para(admin_id)["texto"]
        assert len(almacen.listar_bloqueos_dia(datetime(2026, 5, 5).date())) == 1

        bot.procesar_actualizacion(crear_update_mensaje(admin_id, "/desbloquear 1"))
        assert "eliminado" in tg.ultimo_para(admin_id)["texto"]
        assert almacen.listar_bloqueos_dia(datetime(2026, 5, 5).date()) == []

        # Dueño cancela la cita con motivo y el cliente recibe aviso
        bot.procesar_actualizacion(
            crear_update_mensaje(admin_id, f"/cancelar {cita.id} Corte de luz en el local")
        )
        assert "aviso enviado" in tg.ultimo_para(admin_id)["texto"]
        assert almacen.obtener_cita(cita.id).estado == "cancelada"  # type: ignore[union-attr]
        aviso_cliente = tg.ultimo_para(cliente_id)["texto"]
        assert "cancelada por el negocio" in aviso_cliente
        assert "Corte de luz en el local" in aviso_cliente


def test_escapado_html_de_nombres_y_motivos(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    tz = config_ejemplo.zona_horaria
    ahora = datetime(2026, 5, 4, 9, 0, tzinfo=tz)
    tg = TelegramFalso()
    admin_id = 999
    cliente_id = 101
    nombre_malicioso = '<b>Ana & <script>alert("x")</script></b>'

    with AlmacenCitas(tmp_path / "html.db", tz) as almacen:
        bot = BotCitas(config_ejemplo, almacen, tg, admin_chat_id=admin_id, reloj=lambda: ahora)

        bot.procesar_actualizacion(
            crear_update_callback(
                cliente_id,
                "c:corte:20260505:1000",
                first_name=nombre_malicioso,
                last_name="",
            )
        )

        msg_cliente = tg.ultimo_para(cliente_id)["texto"]
        msg_dueno = tg.ultimo_para(admin_id)["texto"]
        for texto in (msg_cliente, msg_dueno):
            assert "<script>" not in texto
            assert "&lt;script&gt;" in texto
            assert "&amp;" in texto


def test_digitos_unicode_no_rompen_comandos_ni_callbacks(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    tz = config_ejemplo.zona_horaria
    ahora = datetime(2026, 5, 4, 9, 0, tzinfo=tz)
    tg = TelegramFalso()
    admin_id = 999

    with AlmacenCitas(tmp_path / "unicode.db", tz) as almacen:
        bot = BotCitas(config_ejemplo, almacen, tg, admin_chat_id=admin_id, reloj=lambda: ahora)

        # '²'.isdigit() es True en Python, pero int('²') falla si no se valida ASCII
        bot.procesar_actualizacion(crear_update_mensaje(admin_id, "/desbloquear ²"))
        assert "Uso:" in tg.ultimo_para(admin_id)["texto"]

        bot.procesar_actualizacion(crear_update_mensaje(admin_id, "/cancelar ² Motivo"))
        assert "Uso:" in tg.ultimo_para(admin_id)["texto"]

        bot.procesar_actualizacion(crear_update_callback(101, "x:²", callback_id="cb-u1"))
        assert "ya no es válida" in tg.ultimo_para(101)["texto"]

        bot.procesar_actualizacion(crear_update_callback(admin_id, "db:²", callback_id="cb-u2"))
        assert "ya no es válida" in tg.ultimo_para(admin_id)["texto"]


def test_bloquear_rechaza_fechas_pasadas_y_avisa_si_pisa_citas(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    tz = config_ejemplo.zona_horaria
    ahora = datetime(2026, 5, 5, 11, 0, tzinfo=tz)
    tg = TelegramFalso()
    admin_id = 999

    with AlmacenCitas(tmp_path / "bloqueos_aviso.db", tz) as almacen:
        bot = BotCitas(config_ejemplo, almacen, tg, admin_chat_id=admin_id, reloj=lambda: ahora)

        # Fecha/horario ya pasado -> rechazado sin crear bloqueo
        bot.procesar_actualizacion(
            crear_update_mensaje(admin_id, "/bloquear 2026-05-04 10:00 11:00 Ayer")
        )
        assert "ya pasó" in tg.ultimo_para(admin_id)["texto"]
        assert almacen.listar_bloqueos_dia(datetime(2026, 5, 4).date()) == []

        # Cita ya confirmada para mañana 10:00-10:30
        cita = almacen.crear_cita(
            chat_id=101,
            cliente_nombre="Carlos",
            servicio_id="corte",
            servicio_nombre="Corte clásico",
            precio_mxn=180,
            inicio=datetime(2026, 5, 6, 10, 0, tzinfo=tz),
            fin=datetime(2026, 5, 6, 10, 30, tzinfo=tz),
            ahora=ahora,
        )

        # Bloqueo que pisa la cita confirmada -> registra bloqueo y avisa
        bot.procesar_actualizacion(
            crear_update_mensaje(admin_id, "/bloquear 2026-05-06 10:00 11:00 Mantenimiento")
        )
        respuesta = tg.ultimo_para(admin_id)["texto"]
        assert "Bloqueo <b>#1</b> registrado" in respuesta
        assert "Aviso:" in respuesta
        assert f"#{cita.id}" in respuesta
        assert "Carlos" in respuesta
        assert len(almacen.listar_bloqueos_dia(datetime(2026, 5, 6).date())) == 1
