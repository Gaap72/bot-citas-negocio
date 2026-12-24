# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Pruebas de persistencia SQLite, transacciones BEGIN IMMEDIATE y concurrencia."""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from citas.almacen import AlmacenCitas, ErrorSolapamiento
from citas.config import ConfigNegocio


def test_doble_reserva_concurrente_bloqueada(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    """Múltiples hilos compitiendo por el mismo hueco: solo uno puede reservar."""
    ruta_db = tmp_path / "concurrencia.db"
    # Inicializa el esquema antes de lanzar los hilos
    with AlmacenCitas(ruta_db, config_ejemplo.zona_horaria):
        pass

    num_hilos = 6
    barrera = threading.Barrier(num_hilos)
    inicio = datetime(2026, 5, 5, 10, 0, tzinfo=config_ejemplo.zona_horaria)
    fin = inicio + timedelta(minutes=30)
    ahora = datetime(2026, 5, 4, 9, 0, tzinfo=config_ejemplo.zona_horaria)

    exitos: list[int] = []
    solapamientos: list[int] = []
    errores_inesperados: list[Exception] = []
    candado = threading.Lock()

    def intentar_reservar(indice: int) -> None:
        with AlmacenCitas(ruta_db, config_ejemplo.zona_horaria) as almacen:
            barrera.wait()
            try:
                cita = almacen.crear_cita(
                    chat_id=1000 + indice,
                    cliente_nombre=f"Cliente {indice}",
                    servicio_id="corte",
                    servicio_nombre="Corte clásico",
                    precio_mxn=180,
                    inicio=inicio,
                    fin=fin,
                    ahora=ahora,
                )
                with candado:
                    exitos.append(cita.id)
            except ErrorSolapamiento:
                with candado:
                    solapamientos.append(indice)
            except Exception as exc:  # pragma: no cover
                with candado:
                    errores_inesperados.append(exc)

    hilos = [threading.Thread(target=intentar_reservar, args=(i,)) for i in range(num_hilos)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()

    assert not errores_inesperados
    assert len(exitos) == 1
    assert len(solapamientos) == num_hilos - 1


def test_reserva_sobre_bloqueo_y_reutilizacion_tras_cancelar(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    ruta_db = tmp_path / "citas.db"
    tz = config_ejemplo.zona_horaria
    ahora = datetime(2026, 5, 4, 9, 0, tzinfo=tz)
    inicio = datetime(2026, 5, 5, 12, 0, tzinfo=tz)
    fin = datetime(2026, 5, 5, 12, 30, tzinfo=tz)

    with AlmacenCitas(ruta_db, tz) as almacen:
        bloqueo = almacen.crear_bloqueo(
            datetime(2026, 5, 5, 11, 30, tzinfo=tz),
            datetime(2026, 5, 5, 12, 30, tzinfo=tz),
            motivo="Entrega",
        )
        with pytest.raises(ErrorSolapamiento):
            almacen.crear_cita(
                chat_id=1,
                cliente_nombre="Luis",
                servicio_id="corte",
                servicio_nombre="Corte clásico",
                precio_mxn=180,
                inicio=inicio,
                fin=fin,
                ahora=ahora,
            )

        assert almacen.eliminar_bloqueo(bloqueo.id)
        cita1 = almacen.crear_cita(
            chat_id=1,
            cliente_nombre="Luis",
            servicio_id="corte",
            servicio_nombre="Corte clásico",
            precio_mxn=180,
            inicio=inicio,
            fin=fin,
            ahora=ahora,
        )
        assert almacen.cancelar_cita(cita1.id, motivo="Cambio de planes") is not None

        # El hueco quedó libre de nuevo al cancelarse
        cita2 = almacen.crear_cita(
            chat_id=2,
            cliente_nombre="María",
            servicio_id="corte",
            servicio_nombre="Corte clásico",
            precio_mxn=180,
            inicio=inicio,
            fin=fin,
            ahora=ahora,
        )
        assert cita2.id != cita1.id
        assert cita2.estado == "confirmada"


def test_trigger_sqlite_impide_solapamiento_directo(
    tmp_path: Path, config_ejemplo: ConfigNegocio
) -> None:
    ruta_db = tmp_path / "trigger.db"
    tz = config_ejemplo.zona_horaria
    inicio = datetime(2026, 5, 5, 10, 0, tzinfo=tz)
    fin = datetime(2026, 5, 5, 10, 30, tzinfo=tz)
    ahora = datetime(2026, 5, 4, 9, 0, tzinfo=tz)

    with AlmacenCitas(ruta_db, tz) as almacen:
        almacen.crear_cita(
            chat_id=1,
            cliente_nombre="Uno",
            servicio_id="corte",
            servicio_nombre="Corte clásico",
            precio_mxn=180,
            inicio=inicio,
            fin=fin,
            ahora=ahora,
        )

    conn = sqlite3.connect(ruta_db)
    try:
        with pytest.raises(sqlite3.IntegrityError, match="SOLAPAMIENTO_CITA"):
            conn.execute(
                """
                INSERT INTO citas (
                    chat_id, cliente_nombre, servicio_id, servicio_nombre,
                    precio_mxn, inicio_iso, fin_iso, inicio_ts, fin_ts,
                    estado, creada_en_iso
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmada', ?)
                """,
                (
                    2,
                    "Dos",
                    "corte",
                    "Corte clásico",
                    180,
                    (inicio + timedelta(minutes=15)).isoformat(),
                    (fin + timedelta(minutes=15)).isoformat(),
                    int((inicio + timedelta(minutes=15)).timestamp()),
                    int((fin + timedelta(minutes=15)).timestamp()),
                    ahora.isoformat(),
                ),
            )
    finally:
        conn.close()


def test_marcar_completadas(tmp_path: Path, config_ejemplo: ConfigNegocio) -> None:
    tz = config_ejemplo.zona_horaria
    with AlmacenCitas(tmp_path / "estados.db", tz) as almacen:
        pasada = almacen.crear_cita(
            chat_id=1,
            cliente_nombre="Ana",
            servicio_id="corte",
            servicio_nombre="Corte clásico",
            precio_mxn=180,
            inicio=datetime(2026, 5, 5, 10, 0, tzinfo=tz),
            fin=datetime(2026, 5, 5, 10, 30, tzinfo=tz),
            ahora=datetime(2026, 5, 4, 10, 0, tzinfo=tz),
        )
        futura = almacen.crear_cita(
            chat_id=2,
            cliente_nombre="Beto",
            servicio_id="corte",
            servicio_nombre="Corte clásico",
            precio_mxn=180,
            inicio=datetime(2026, 5, 5, 16, 0, tzinfo=tz),
            fin=datetime(2026, 5, 5, 16, 30, tzinfo=tz),
            ahora=datetime(2026, 5, 4, 10, 0, tzinfo=tz),
        )

        cambiadas = almacen.marcar_completadas(datetime(2026, 5, 5, 11, 0, tzinfo=tz))
        assert cambiadas == 1
        cita_pasada = almacen.obtener_cita(pasada.id)
        cita_futura = almacen.obtener_cita(futura.id)
        assert cita_pasada is not None and cita_pasada.estado == "completada"
        assert cita_futura is not None and cita_futura.estado == "confirmada"
