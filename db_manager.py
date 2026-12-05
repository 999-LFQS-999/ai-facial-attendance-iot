"""
=============================================================================
MÓDULO DE BASE DE DATOS - SISTEMA DE ASISTENCIA IOT
=============================================================================
Gestor de persistencia SQLite3 con lógica de Cooldown (5 minutos) para evitar
registros duplicados y sobrecarga en la base de datos.
"""

from __future__ import annotations
import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import config

try:
    import pandas as pd
    HAS_PANDAS = True
except ImportError:
    HAS_PANDAS = False


class Database:
    """
    Clase para la gestión de base de datos SQLite para el Sistema de Asistencia IoT.
    Implementa control de concurrencia y cooldown por persona.
    """

    def __init__(self, db_path: Optional[Path | str] = None, cooldown_seconds: int = config.COOLDOWN_SECONDS) -> None:
        """
        Inicializa la base de datos y crea las tablas necesarias si no existen.

        :param db_path: Ruta al archivo SQLite (compatible con Windows / Unix).
        :param cooldown_seconds: Ventana de tiempo (segundos) durante la cual
                                 se ignoran registros repetidos de la misma persona.
        """
        if db_path is None:
            self.db_path = config.DB_PATH
        else:
            self.db_path = Path(db_path)

        self.cooldown_seconds: int = cooldown_seconds
        self._inicializar_bd()

    def _conectar(self) -> sqlite3.Connection:
        """
        Crea una nueva conexión SQLite con configuración adecuada.
        """
        # Asegurar que el directorio padre existe
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _inicializar_bd(self) -> None:
        """
        Crea la tabla 'registros' con las columnas requeridas: ID, Nombre, Fecha, Hora
        e índice de rendimiento sobre nombre y fecha.
        """
        ddl = """
        CREATE TABLE IF NOT EXISTS registros (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            fecha TEXT NOT NULL,
            hora TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_nombre_timestamp ON registros(nombre, timestamp);
        CREATE INDEX IF NOT EXISTS idx_fecha ON registros(fecha);
        """
        with self._conectar() as conn:
            cursor = conn.cursor()
            cursor.executescript(ddl)
            conn.commit()

    def registrar_asistencia(self, nombre: str) -> Tuple[bool, str]:
        """
        Registra la asistencia de una persona respetando el cooldown de 5 minutos.

        :param nombre: Nombre de la persona identificada (ej. 'Alex', 'Janet', 'Luis').
        :return: Tupla (exito: bool, mensaje: str).
                 exito = True si se guardó el registro.
                 exito = False si fue bloqueado por el cooldown.
        """
        nombre_limpio = nombre.strip().title()
        ahora = datetime.now()
        fecha_str = ahora.strftime("%Y-%m-%d")
        hora_str = ahora.strftime("%H:%M:%S")

        # Verificar último registro dentro del periodo de cooldown
        with self._conectar() as conn:
            cursor = conn.cursor()
            query_verificacion = """
                SELECT id, fecha, hora, timestamp 
                FROM registros 
                WHERE nombre = ? 
                ORDER BY id DESC 
                LIMIT 1
            """
            cursor.execute(query_verificacion, (nombre_limpio,))
            ultimo_registro = cursor.fetchone()

            if ultimo_registro:
                # Comprobar la diferencia de tiempo
                # Intentamos parsear la fecha y hora combinadas
                try:
                    fecha_ultimo = ultimo_registro["fecha"]
                    hora_ultimo = ultimo_registro["hora"]
                    dt_ultimo = datetime.strptime(f"{fecha_ultimo} {hora_ultimo}", "%Y-%m-%d %H:%M:%S")
                    diferencia_segundos = (ahora - dt_ultimo).total_seconds()

                    if diferencia_segundos < self.cooldown_seconds:
                        tiempo_restante = int(self.cooldown_seconds - diferencia_segundos)
                        minutos_restantes = tiempo_restante // 60
                        segs_restantes = tiempo_restante % 60
                        mensaje = (
                            f"COOLDOWN ACTIVO: '{nombre_limpio}' ya fue registrado hace "
                            f"{int(diferencia_segundos)}s. Esperar {minutos_restantes}m {segs_restantes}s."
                        )
                        return False, mensaje
                except Exception as e:
                    # En caso de error de parseo de fecha, continuamos con la inserción
                    pass

            # Si superó el cooldown o es su primer registro del día, procedemos a insertar
            query_insert = """
                INSERT INTO registros (nombre, fecha, hora, timestamp)
                VALUES (?, ?, ?, ?)
            """
            cursor.execute(query_insert, (nombre_limpio, fecha_str, hora_str, ahora.isoformat()))
            conn.commit()

        mensaje = f"ASISTENCIA REGISTRADA: {nombre_limpio} a las {hora_str} ({fecha_str})"
        return True, mensaje

    def obtener_todos_los_registros(self) -> Any:
        """
        Retorna un DataFrame de pandas (o lista de dicts si pandas no está disponible)
        con todos los registros ordenados del más reciente al más antiguo.
        """
        query = """
            SELECT id AS ID, nombre AS Nombre, fecha AS Fecha, hora AS Hora, timestamp AS Timestamp
            FROM registros
            ORDER BY id DESC
        """
        with self._conectar() as conn:
            if HAS_PANDAS:
                return pd.read_sql_query(query, conn)
            cursor = conn.cursor()
            cursor.execute(query)
            return [dict(row) for row in cursor.fetchall()]

    def obtener_registros_hoy(self) -> Any:
        """
        Retorna los registros de la fecha actual.
        """
        hoy = datetime.now().strftime("%Y-%m-%d")
        query = """
            SELECT id AS ID, nombre AS Nombre, fecha AS Fecha, hora AS Hora, timestamp AS Timestamp
            FROM registros
            WHERE fecha = ?
            ORDER BY id DESC
        """
        with self._conectar() as conn:
            if HAS_PANDAS:
                return pd.read_sql_query(query, conn, params=(hoy,))
            cursor = conn.cursor()
            cursor.execute(query, (hoy,))
            return [dict(row) for row in cursor.fetchall()]

    def obtener_kpis_hoy(self) -> Dict[str, Any]:
        """
        Calcula las métricas clave (KPIs) para el día actual.
        """
        hoy = datetime.now().strftime("%Y-%m-%d")
        with self._conectar() as conn:
            cursor = conn.cursor()
            
            # Total registros hoy
            cursor.execute("SELECT COUNT(*) FROM registros WHERE fecha = ?", (hoy,))
            total_hoy = cursor.fetchone()[0]

            # Personas únicas hoy
            cursor.execute("SELECT COUNT(DISTINCT nombre) FROM registros WHERE fecha = ?", (hoy,))
            unicos_hoy = cursor.fetchone()[0]

            # Último registro global
            cursor.execute("SELECT nombre, hora, fecha FROM registros ORDER BY id DESC LIMIT 1")
            ultimo = cursor.fetchone()
            if ultimo:
                ultima_persona = f"{ultimo['nombre']} ({ultimo['hora']})"
            else:
                ultima_persona = "Sin registros aún"

        return {
            "total_hoy": total_hoy,
            "unicos_hoy": unicos_hoy,
            "ultima_persona": ultima_persona,
            "fecha_actual": hoy
        }

    def obtener_conteo_por_persona_hoy(self) -> Any:
        """
        Retorna la cantidad de registros por persona en el día de hoy.
        """
        hoy = datetime.now().strftime("%Y-%m-%d")
        query = """
            SELECT nombre AS Nombre, COUNT(*) AS Total
            FROM registros
            WHERE fecha = ?
            GROUP BY nombre
            ORDER BY Total DESC
        """
        with self._conectar() as conn:
            if HAS_PANDAS:
                return pd.read_sql_query(query, conn, params=(hoy,))
            cursor = conn.cursor()
            cursor.execute(query, (hoy,))
            return [dict(row) for row in cursor.fetchall()]


    def eliminar_persona(self, nombre: str) -> Tuple[bool, int, str]:
        """
        Elimina todos los registros de asistencia de una persona específica en la base de datos.

        :param nombre: Nombre de la persona a eliminar (ej. 'Alex', 'Luis Quispe').
        :return: Tupla (exito: bool, filas_eliminadas: int, mensaje: str).
        """
        nombre_limpio = nombre.strip()
        if not nombre_limpio:
            return False, 0, "El nombre no puede estar vacío."

        with self._conectar() as conn:
            cursor = conn.cursor()
            # Búsqueda insensible a mayúsculas/minúsculas y espacios
            cursor.execute(
                "SELECT COUNT(*) FROM registros WHERE UPPER(TRIM(nombre)) = UPPER(TRIM(?))",
                (nombre_limpio,)
            )
            total_filas = cursor.fetchone()[0]

            cursor.execute(
                "DELETE FROM registros WHERE UPPER(TRIM(nombre)) = UPPER(TRIM(?))",
                (nombre_limpio,)
            )
            conn.commit()

        mensaje = f"Se eliminaron {total_filas} registros de asistencia de '{nombre_limpio}' en la base de datos."
        return True, total_filas, mensaje


# Instancia por defecto para importación directa
db = Database()


if __name__ == "__main__":
    print("=== Probando Módulo de Base de Datos ===")
    test_db = Database()
    print("Insertando registro 1: Alex...")
    ok1, msg1 = test_db.registrar_asistencia("Alex")
    print(f"Resultado: {ok1} -> {msg1}")

    print("Intentando registrar a Alex inmediatamente (debe disparar Cooldown)...")
    ok2, msg2 = test_db.registrar_asistencia("Alex")
    print(f"Resultado: {ok2} -> {msg2}")

    print("Insertando registro 2: Janet...")
    ok3, msg3 = test_db.registrar_asistencia("Janet")
    print(f"Resultado: {ok3} -> {msg3}")

    print("\nRegistros en BD:")
    print(test_db.obtener_todos_los_registros())
    print("\nKPIs del día:")
    print(test_db.obtener_kpis_hoy())
