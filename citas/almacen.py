# SPDX-FileCopyrightText: 2026 Genaro Aurelio Antonio Pacheco (Gaap72)
# SPDX-License-Identifier: MIT
# https://github.com/Gaap72/bot-citas-negocio · gaap72-fp-90fb175938
"""Almacenamiento SQLite con transacciones BEGIN IMMEDIATE y protección contra solapamientos."""

from __future__ import annotations

import sqlite3
import threading
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Literal

from citas.agenda import Bloqueo, Cita, asegurar_zona

TipoRecordatorio = Literal["24h", "2h"]


class ErrorSolapamiento(Exception):
    """Se lanza cuando una cita nueva se solapa con otra cita confirmada o con un bloqueo."""


_ESQUEMA_SQL = """
CREATE TABLE IF NOT EXISTS citas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    cliente_nombre TEXT NOT NULL,
    servicio_id TEXT NOT NULL,
    servicio_nombre TEXT NOT NULL,
    precio_mxn INTEGER NOT NULL,
    inicio_iso TEXT NOT NULL,
    fin_iso TEXT NOT NULL,
    inicio_ts INTEGER NOT NULL,
    fin_ts INTEGER NOT NULL,
    estado TEXT NOT NULL CHECK (estado IN ('confirmada', 'cancelada', 'completada')),
    recordatorio_24h_enviado INTEGER NOT NULL DEFAULT 0 CHECK (recordatorio_24h_enviado IN (0, 1)),
    recordatorio_2h_enviado INTEGER NOT NULL DEFAULT 0 CHECK (recordatorio_2h_enviado IN (0, 1)),
    motivo_cancelacion TEXT,
    creada_en_iso TEXT NOT NULL,
    CHECK (fin_ts > inicio_ts)
);

CREATE INDEX IF NOT EXISTS idx_citas_estado_inicio ON citas (estado, inicio_ts, fin_ts);
CREATE INDEX IF NOT EXISTS idx_citas_chat_inicio ON citas (chat_id, inicio_ts);

CREATE TABLE IF NOT EXISTS bloqueos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inicio_iso TEXT NOT NULL,
    fin_iso TEXT NOT NULL,
    inicio_ts INTEGER NOT NULL,
    fin_ts INTEGER NOT NULL,
    motivo TEXT NOT NULL DEFAULT '',
    CHECK (fin_ts > inicio_ts)
);

CREATE INDEX IF NOT EXISTS idx_bloqueos_rango ON bloqueos (inicio_ts, fin_ts);

CREATE TRIGGER IF NOT EXISTS trg_citas_sin_solapamiento_insert
BEFORE INSERT ON citas
WHEN NEW.estado = 'confirmada'
BEGIN
    SELECT CASE
        WHEN EXISTS (
            SELECT 1 FROM citas
            WHERE estado = 'confirmada'
              AND inicio_ts < NEW.fin_ts
              AND fin_ts > NEW.inicio_ts
        ) THEN RAISE(ABORT, 'SOLAPAMIENTO_CITA')
    END;
END;

CREATE TRIGGER IF NOT EXISTS trg_citas_sin_solapamiento_update
BEFORE UPDATE ON citas
WHEN NEW.estado = 'confirmada'
BEGIN
    SELECT CASE
        WHEN EXISTS (
            SELECT 1 FROM citas
            WHERE estado = 'confirmada'
              AND id != NEW.id
              AND inicio_ts < NEW.fin_ts
              AND fin_ts > NEW.inicio_ts
        ) THEN RAISE(ABORT, 'SOLAPAMIENTO_CITA')
    END;
END;
"""


class AlmacenCitas:
    """Repositorio SQLite seguro para concurrencia de citas y bloqueos."""

    def __init__(self, ruta_db: str | Path, zona_horaria: timezone) -> None:
        self.ruta_db = str(ruta_db)
        self.zona_horaria = zona_horaria
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            self.ruta_db,
            timeout=10.0,
            isolation_level=None,  # Control explícito de transacciones (BEGIN IMMEDIATE)
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        self._inicializar()

    def _inicializar(self) -> None:
        with self._lock:
            self._conn.execute("PRAGMA busy_timeout = 5000")
            if self.ruta_db != ":memory:":
                self._conn.execute("PRAGMA journal_mode = WAL")
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._conn.executescript(_ESQUEMA_SQL)

    def cerrar(self) -> None:
        """Cierra la conexión SQLite."""
        with self._lock:
            self._conn.close()

    def __enter__(self) -> AlmacenCitas:
        return self

    def __exit__(self, *_: object) -> None:
        self.cerrar()

    def _fila_a_cita(self, fila: sqlite3.Row) -> Cita:
        return Cita(
            id=int(fila["id"]),
            chat_id=int(fila["chat_id"]),
            cliente_nombre=str(fila["cliente_nombre"]),
            servicio_id=str(fila["servicio_id"]),
            servicio_nombre=str(fila["servicio_nombre"]),
            precio_mxn=int(fila["precio_mxn"]),
            inicio=datetime.fromisoformat(str(fila["inicio_iso"])).astimezone(self.zona_horaria),
            fin=datetime.fromisoformat(str(fila["fin_iso"])).astimezone(self.zona_horaria),
            estado=str(fila["estado"]),
            recordatorio_24h_enviado=bool(fila["recordatorio_24h_enviado"]),
            recordatorio_2h_enviado=bool(fila["recordatorio_2h_enviado"]),
            motivo_cancelacion=(
                str(fila["motivo_cancelacion"]) if fila["motivo_cancelacion"] is not None else None
            ),
            creada_en=datetime.fromisoformat(str(fila["creada_en_iso"])).astimezone(
                self.zona_horaria
            ),
        )

    def _fila_a_bloqueo(self, fila: sqlite3.Row) -> Bloqueo:
        return Bloqueo(
            id=int(fila["id"]),
            inicio=datetime.fromisoformat(str(fila["inicio_iso"])).astimezone(self.zona_horaria),
            fin=datetime.fromisoformat(str(fila["fin_iso"])).astimezone(self.zona_horaria),
            motivo=str(fila["motivo"]),
        )

    def crear_cita(
        self,
        *,
        chat_id: int,
        cliente_nombre: str,
        servicio_id: str,
        servicio_nombre: str,
        precio_mxn: int,
        inicio: datetime,
        fin: datetime,
        ahora: datetime,
    ) -> Cita:
        """Inserta una cita confirmada verificando solapamientos dentro de BEGIN IMMEDIATE."""
        inicio_local = asegurar_zona(inicio, self.zona_horaria)
        fin_local = asegurar_zona(fin, self.zona_horaria)
        ahora_local = asegurar_zona(ahora, self.zona_horaria)
        if fin_local <= inicio_local:
            raise ValueError("La hora de fin debe ser posterior a la hora de inicio.")

        inicio_ts = int(inicio_local.timestamp())
        fin_ts = int(fin_local.timestamp())

        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                solapada = self._conn.execute(
                    """
                    SELECT id FROM citas
                    WHERE estado = 'confirmada'
                      AND inicio_ts < ?
                      AND fin_ts > ?
                    LIMIT 1
                    """,
                    (fin_ts, inicio_ts),
                ).fetchone()
                if solapada is not None:
                    raise ErrorSolapamiento("Ya existe una cita confirmada en ese horario.")

                bloqueada = self._conn.execute(
                    """
                    SELECT id FROM bloqueos
                    WHERE inicio_ts < ?
                      AND fin_ts > ?
                    LIMIT 1
                    """,
                    (fin_ts, inicio_ts),
                ).fetchone()
                if bloqueada is not None:
                    raise ErrorSolapamiento("Ese horario está bloqueado por el negocio.")

                cursor = self._conn.execute(
                    """
                    INSERT INTO citas (
                        chat_id, cliente_nombre, servicio_id, servicio_nombre,
                        precio_mxn, inicio_iso, fin_iso, inicio_ts, fin_ts,
                        estado, creada_en_iso
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmada', ?)
                    """,
                    (
                        chat_id,
                        cliente_nombre,
                        servicio_id,
                        servicio_nombre,
                        precio_mxn,
                        inicio_local.isoformat(),
                        fin_local.isoformat(),
                        inicio_ts,
                        fin_ts,
                        ahora_local.isoformat(),
                    ),
                )
                cita_id = int(cursor.lastrowid)
                fila = self._conn.execute(
                    "SELECT * FROM citas WHERE id = ?", (cita_id,)
                ).fetchone()
                self._conn.execute("COMMIT")
            except sqlite3.IntegrityError as exc:
                self._conn.execute("ROLLBACK")
                if "SOLAPAMIENTO_CITA" in str(exc):
                    raise ErrorSolapamiento(
                        "Ya existe una cita confirmada en ese horario."
                    ) from exc
                raise
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

        assert fila is not None
        return self._fila_a_cita(fila)

    def obtener_cita(self, cita_id: int) -> Cita | None:
        """Obtiene una cita por su ID o None si no existe."""
        with self._lock:
            fila = self._conn.execute("SELECT * FROM citas WHERE id = ?", (cita_id,)).fetchone()
        return self._fila_a_cita(fila) if fila is not None else None

    def listar_citas_rango(
        self,
        inicio: datetime,
        fin: datetime,
        *,
        solo_confirmadas: bool = True,
    ) -> list[Cita]:
        """Lista citas que se solapan con el rango [inicio, fin)."""
        ini_ts = int(asegurar_zona(inicio, self.zona_horaria).timestamp())
        fin_ts = int(asegurar_zona(fin, self.zona_horaria).timestamp())
        consulta = "SELECT * FROM citas WHERE inicio_ts < ? AND fin_ts > ?"
        if solo_confirmadas:
            consulta += " AND estado = 'confirmada'"
        consulta += " ORDER BY inicio_ts ASC, id ASC"
        with self._lock:
            filas = self._conn.execute(consulta, (fin_ts, ini_ts)).fetchall()
        return [self._fila_a_cita(f) for f in filas]

    def listar_citas_dia(self, fecha: date, *, solo_confirmadas: bool = True) -> list[Cita]:
        """Lista las citas que caen en un día calendario del negocio."""
        inicio_dia = datetime.combine(fecha, time(0, 0), tzinfo=self.zona_horaria)
        fin_dia = inicio_dia + timedelta(days=1)
        return self.listar_citas_rango(inicio_dia, fin_dia, solo_confirmadas=solo_confirmadas)

    def listar_citas_futuras_cliente(self, chat_id: int, ahora: datetime) -> list[Cita]:
        """Lista las citas confirmadas futuras de un cliente."""
        ahora_ts = int(asegurar_zona(ahora, self.zona_horaria).timestamp())
        with self._lock:
            filas = self._conn.execute(
                """
                SELECT * FROM citas
                WHERE chat_id = ?
                  AND estado = 'confirmada'
                  AND inicio_ts >= ?
                ORDER BY inicio_ts ASC, id ASC
                """,
                (chat_id, ahora_ts),
            ).fetchall()
        return [self._fila_a_cita(f) for f in filas]

    def cancelar_cita(self, cita_id: int, motivo: str | None = None) -> Cita | None:
        """Marca una cita confirmada como cancelada; devuelve None si no estaba activa."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cursor = self._conn.execute(
                    """
                    UPDATE citas
                    SET estado = 'cancelada', motivo_cancelacion = ?
                    WHERE id = ? AND estado = 'confirmada'
                    """,
                    (motivo, cita_id),
                )
                if cursor.rowcount == 0:
                    self._conn.execute("ROLLBACK")
                    return None
                fila = self._conn.execute(
                    "SELECT * FROM citas WHERE id = ?", (cita_id,)
                ).fetchone()
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
        return self._fila_a_cita(fila) if fila is not None else None

    def marcar_completadas(self, ahora: datetime) -> int:
        """Marca como 'completada' las citas confirmadas cuya hora de fin ya pasó."""
        ahora_ts = int(asegurar_zona(ahora, self.zona_horaria).timestamp())
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cursor = self._conn.execute(
                    """
                    UPDATE citas
                    SET estado = 'completada'
                    WHERE estado = 'confirmada' AND fin_ts <= ?
                    """,
                    (ahora_ts,),
                )
                cantidad = cursor.rowcount
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
        return cantidad

    def crear_bloqueo(self, inicio: datetime, fin: datetime, motivo: str = "") -> Bloqueo:
        """Registra un bloqueo manual de horario."""
        inicio_local = asegurar_zona(inicio, self.zona_horaria)
        fin_local = asegurar_zona(fin, self.zona_horaria)
        if fin_local <= inicio_local:
            raise ValueError("La hora de fin del bloqueo debe ser posterior al inicio.")
        inicio_ts = int(inicio_local.timestamp())
        fin_ts = int(fin_local.timestamp())
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cursor = self._conn.execute(
                    """
                    INSERT INTO bloqueos (inicio_iso, fin_iso, inicio_ts, fin_ts, motivo)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        inicio_local.isoformat(),
                        fin_local.isoformat(),
                        inicio_ts,
                        fin_ts,
                        motivo.strip(),
                    ),
                )
                bloqueo_id = int(cursor.lastrowid)
                fila = self._conn.execute(
                    "SELECT * FROM bloqueos WHERE id = ?", (bloqueo_id,)
                ).fetchone()
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
        assert fila is not None
        return self._fila_a_bloqueo(fila)

    def eliminar_bloqueo(self, bloqueo_id: int) -> bool:
        """Elimina un bloqueo por ID. Devuelve True si existía."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cursor = self._conn.execute("DELETE FROM bloqueos WHERE id = ?", (bloqueo_id,))
                eliminado = cursor.rowcount > 0
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
        return eliminado

    def listar_bloqueos_rango(self, inicio: datetime, fin: datetime) -> list[Bloqueo]:
        """Lista bloqueos que se solapan con [inicio, fin)."""
        ini_ts = int(asegurar_zona(inicio, self.zona_horaria).timestamp())
        fin_ts = int(asegurar_zona(fin, self.zona_horaria).timestamp())
        with self._lock:
            filas = self._conn.execute(
                """
                SELECT * FROM bloqueos
                WHERE inicio_ts < ? AND fin_ts > ?
                ORDER BY inicio_ts ASC, id ASC
                """,
                (fin_ts, ini_ts),
            ).fetchall()
        return [self._fila_a_bloqueo(f) for f in filas]

    def listar_bloqueos_dia(self, fecha: date) -> list[Bloqueo]:
        """Lista los bloqueos de un día calendario del negocio."""
        inicio_dia = datetime.combine(fecha, time(0, 0), tzinfo=self.zona_horaria)
        fin_dia = inicio_dia + timedelta(days=1)
        return self.listar_bloqueos_rango(inicio_dia, fin_dia)

    def listar_bloqueos_futuros(self, ahora: datetime) -> list[Bloqueo]:
        """Lista bloqueos cuya hora de fin todavía no pasa."""
        ahora_ts = int(asegurar_zona(ahora, self.zona_horaria).timestamp())
        with self._lock:
            filas = self._conn.execute(
                """
                SELECT * FROM bloqueos
                WHERE fin_ts > ?
                ORDER BY inicio_ts ASC, id ASC
                """,
                (ahora_ts,),
            ).fetchall()
        return [self._fila_a_bloqueo(f) for f in filas]

    def obtener_citas_para_recordatorio(
        self, ahora: datetime, tipo: TipoRecordatorio
    ) -> list[Cita]:
        """Devuelve citas confirmadas futuras pendientes de recibir recordatorio de 24h o 2h."""
        ahora_local = asegurar_zona(ahora, self.zona_horaria)
        ahora_ts = int(ahora_local.timestamp())

        if tipo == "24h":
            columna = "recordatorio_24h_enviado"
            min_ts = int((ahora_local + timedelta(hours=2)).timestamp())
            max_ts = int((ahora_local + timedelta(hours=24)).timestamp())
            consulta = f"""
                SELECT * FROM citas
                WHERE estado = 'confirmada'
                  AND {columna} = 0
                  AND inicio_ts > ?
                  AND inicio_ts <= ?
                ORDER BY inicio_ts ASC
            """
            parametros = (min_ts, max_ts)
        elif tipo == "2h":
            columna = "recordatorio_2h_enviado"
            max_ts = int((ahora_local + timedelta(hours=2)).timestamp())
            consulta = f"""
                SELECT * FROM citas
                WHERE estado = 'confirmada'
                  AND {columna} = 0
                  AND inicio_ts > ?
                  AND inicio_ts <= ?
                ORDER BY inicio_ts ASC
            """
            parametros = (ahora_ts, max_ts)
        else:
            raise ValueError(f"Tipo de recordatorio inválido: {tipo}")

        with self._lock:
            filas = self._conn.execute(consulta, parametros).fetchall()
        citas = [self._fila_a_cita(f) for f in filas]
        # Si la cita se reservó con menos antelación que el aviso, el cliente acaba de
        # recibir la confirmación: no tiene sentido enviarle el recordatorio enseguida.
        antelacion = timedelta(hours=24 if tipo == "24h" else 2)
        return [
            c for c in citas if c.creada_en is None or (c.inicio - c.creada_en) >= antelacion
        ]

    def marcar_recordatorio_enviado(self, cita_id: int, tipo: TipoRecordatorio) -> bool:
        """Marca el recordatorio como enviado una sola vez (devuelve True si cambió de 0 a 1)."""
        if tipo == "24h":
            columna = "recordatorio_24h_enviado"
        elif tipo == "2h":
            columna = "recordatorio_2h_enviado"
        else:
            raise ValueError(f"Tipo de recordatorio inválido: {tipo}")

        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                cursor = self._conn.execute(
                    f"""
                    UPDATE citas
                    SET {columna} = 1
                    WHERE id = ? AND estado = 'confirmada' AND {columna} = 0
                    """,
                    (cita_id,),
                )
                actualizado = cursor.rowcount > 0
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
        return actualizado
