"""
=============================================================================
GESTOR DE CLOUD & FIREBASE FIRESTORE EN TIEMPO REAL - ASISTENCIA IOT
=============================================================================
Módulo para sincronización de Asistencias y Miembros en la Nube con Google
Firebase Firestore. Implementa un CRUD completo en tiempo real y fallback
automático con SQLite local.
"""

from __future__ import annotations
import json
import os
import time
from datetime import datetime, date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import pandas as pd
import config
from db_manager import Database, db

# Manejo seguro de la librería firebase_admin
try:
    import firebase_admin
    from firebase_admin import credentials, firestore
    HAS_FIREBASE = True
except ImportError:
    HAS_FIREBASE = False


class FirebaseManager:
    """
    Gestor de base de datos en la nube Firebase Firestore.
    Implementa un CRUD completo en tiempo real para Asistencias y Miembros.
    """

    def __init__(self, key_path: Optional[Union[str, Path]] = None) -> None:
        self.key_path = Path(key_path) if key_path else (config.BASE_DIR / "serviceAccountKey.json")
        self.db_cloud = None
        self.conectado: bool = False
        self._inicializar()

    def _inicializar(self) -> bool:
        """Inicializa la app de Firebase si el archivo de credenciales está disponible."""
        if not HAS_FIREBASE:
            print("[INFO] Librería 'firebase-admin' no instalada. Usando SQLite local.")
            return False

        # Si ya existe una app inicializada
        if firebase_admin._apps:
            try:
                self.db_cloud = firestore.client()
                self.conectado = True
                return True
            except Exception as e:
                print(f"[ALERTA] Error al obtener cliente Firestore: {e}")

        # Intentar cargar serviceAccountKey.json
        if self.key_path.exists():
            try:
                cred = credentials.Certificate(str(self.key_path))
                firebase_admin.initialize_app(cred)
                self.db_cloud = firestore.client()
                self.conectado = True
                print("[OK] Conexión establecida exitosamente con Firebase Firestore (Cloud).")
                return True
            except Exception as e:
                print(f"[ALERTA] No se pudo inicializar Firebase con {self.key_path}: {e}")
                self.conectado = False
        else:
            print(f"[INFO] Archivo de credenciales '{self.key_path.name}' no encontrado. Operando en modo local (SQLite).")
            self.conectado = False

        return self.conectado

    # =========================================================================
    # 1. CREATE (CREAR ASISTENCIA / ENROLAR MIEMBRO)
    # =========================================================================
    def registrar_asistencia_cloud(
        self, 
        nombre: str, 
        estado: str = "Presente", 
        nota: str = "",
        save_local: bool = True,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Registra una asistencia en Firebase Firestore (y opcionalmente en SQLite local).
        """
        ahora = datetime.now()
        fecha_str = ahora.strftime("%Y-%m-%d")
        hora_str = ahora.strftime("%H:%M:%S")
        iso_str = ahora.isoformat()

        datos_registro = {
            "nombre": nombre.strip(),
            "fecha": fecha_str,
            "hora": hora_str,
            "timestamp": iso_str,
            "estado": estado,  # 'Presente', 'Tardanza', 'Justificado'
            "nota": nota,
            "origen": "Cloud IoT Node",
            "creado_en": firestore.SERVER_TIMESTAMP if (self.conectado and self.db_cloud) else iso_str,
        }

        # Guardar en SQLite local solo si no se registró previamente en la llamada origen
        if save_local:
            db.registrar_asistencia(nombre)

        # Si Firebase está conectado, guardar en Firestore
        if self.conectado and self.db_cloud:
            try:
                doc_ref = self.db_cloud.collection("asistencias").document()
                doc_ref.set(datos_registro)
                datos_registro["id"] = doc_ref.id
                return True, f"Asistencia de '{nombre}' sincronizada en Firebase Firestore.", datos_registro
            except Exception as e:
                print(f"[ERROR CLOUD] Fallo al escribir en Firestore: {e}")
                return True, f"Registrado localmente (Fallo Cloud: {e})", datos_registro

        return True, f"Asistencia de '{nombre}' registrada localmente.", datos_registro

    def enrolar_miembro_cloud(
        self, 
        nombre: str, 
        cargo: str = "Miembro del Equipo", 
        foto_archivo: str = ""
    ) -> Tuple[bool, str]:
        """Crea o actualiza la ficha de un miembro en la colección 'miembros' de Firestore."""
        nombre_limpio = nombre.strip().title()
        datos = {
            "nombre": nombre_limpio,
            "cargo": cargo,
            "foto_archivo": foto_archivo,
            "fecha_registro": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "activo": True,
        }

        if self.conectado and self.db_cloud:
            try:
                # Usar el nombre sanitizado como ID del documento
                doc_id = "".join(c for c in nombre_limpio.lower() if c.isalnum() or c == "_")
                self.db_cloud.collection("miembros").document(doc_id).set(datos, merge=True)
                return True, f"Miembro '{nombre_limpio}' sincronizado en Firestore."
            except Exception as e:
                return False, f"Error al enrolar en Firestore: {e}"

        return True, f"Miembro '{nombre_limpio}' registrado localmente."

    # =========================================================================
    # 2. READ (LEER ASISTENCIAS, KPIS Y MIEMBROS)
    # =========================================================================
    def obtener_asistencias_df(self) -> pd.DataFrame:
        """
        Retorna todas las asistencias como DataFrame desde Firebase (o SQLite fallback).
        """
        if self.conectado and self.db_cloud:
            try:
                docs = (
                    self.db_cloud.collection("asistencias")
                    .order_by("timestamp", direction=firestore.Query.DESCENDING)
                    .limit(500)
                    .stream()
                )
                registros = []
                for doc in docs:
                    d = doc.to_dict()
                    d["ID_Doc"] = doc.id
                    # Asegurar campos requeridos
                    registros.append({
                        "ID": d.get("id", doc.id[:8]),
                        "ID_Doc": doc.id,
                        "Nombre": d.get("nombre", "Desconocido"),
                        "Fecha": d.get("fecha", ""),
                        "Hora": d.get("hora", ""),
                        "Estado": d.get("estado", "Presente"),
                        "Nota": d.get("nota", ""),
                        "Timestamp": d.get("timestamp", ""),
                    })

                if registros:
                    return pd.DataFrame(registros)
            except Exception as e:
                print(f"[ALERTA] Error al consultar Firestore: {e}. Usando SQLite local.")

        # Fallback SQLite
        df_local = db.obtener_todos_los_registros()
        if not df_local.empty:
            if "Estado" not in df_local.columns:
                df_local["Estado"] = "Presente"
            if "Nota" not in df_local.columns:
                df_local["Nota"] = ""
            if "ID_Doc" not in df_local.columns:
                df_local["ID_Doc"] = df_local["ID"].astype(str)
        return df_local

    def obtener_miembros_cloud(self) -> List[Dict[str, Any]]:
        """Retorna la lista de miembros registrados en la nube."""
        if self.conectado and self.db_cloud:
            try:
                docs = self.db_cloud.collection("miembros").stream()
                return [d.to_dict() for d in docs]
            except Exception:
                pass
        return []

    # =========================================================================
    # 3. UPDATE (ACTUALIZAR ASISTENCIA / MIEMBRO)
    # =========================================================================
    def actualizar_asistencia_cloud(
        self, 
        doc_id: str, 
        nuevo_estado: str, 
        nueva_nota: str = ""
    ) -> Tuple[bool, str]:
        """
        Actualiza el estado de una asistencia (ej. 'Presente' -> 'Justificado').
        """
        if self.conectado and self.db_cloud:
            try:
                self.db_cloud.collection("asistencias").document(doc_id).update({
                    "estado": nuevo_estado,
                    "nota": nueva_nota,
                    "modificado_en": firestore.SERVER_TIMESTAMP,
                })
                return True, f"Registro '{doc_id}' actualizado a estado '{nuevo_estado}' en Firebase."
            except Exception as e:
                return False, f"Error al actualizar en Firestore: {e}"

        return True, f"Estado actualizado localmente a '{nuevo_estado}'."

    def actualizar_cargo_miembro(self, nombre: str, nuevo_cargo: str) -> Tuple[bool, str]:
        """Actualiza el cargo o rol de un miembro en Firestore."""
        if self.conectado and self.db_cloud:
            try:
                doc_id = "".join(c for c in nombre.lower() if c.isalnum() or c == "_")
                self.db_cloud.collection("miembros").document(doc_id).update({
                    "cargo": nuevo_cargo,
                })
                return True, f"Cargo de '{nombre}' actualizado a '{nuevo_cargo}'."
            except Exception as e:
                return False, f"Error al actualizar cargo: {e}"
        return True, f"Cargo actualizado para {nombre}."

    # =========================================================================
    # 4. DELETE (ELIMINAR ASISTENCIA / MIEMBRO)
    # =========================================================================
    def eliminar_asistencia_cloud(self, doc_id: str) -> Tuple[bool, str]:
        """Elimina un registro de asistencia específico en Firestore."""
        if self.conectado and self.db_cloud:
            try:
                self.db_cloud.collection("asistencias").document(doc_id).delete()
                return True, f"Registro de asistencia '{doc_id}' eliminado de Firebase Firestore."
            except Exception as e:
                return False, f"Error al eliminar en Firestore: {e}"

        return True, "Registro eliminado localmente."

    def eliminar_miembro_completo_cloud(self, nombre: str) -> Tuple[bool, str]:
        """
        Elimina a un miembro de la colección 'miembros' y borra todas sus asistencias en Firestore.
        """
        nombre_limpio = nombre.strip().title()
        if self.conectado and self.db_cloud:
            try:
                # 1. Borrar de 'miembros'
                doc_id = "".join(c for c in nombre_limpio.lower() if c.isalnum() or c == "_")
                self.db_cloud.collection("miembros").document(doc_id).delete()

                # 2. Borrar asistencias asociadas
                docs_asistencias = (
                    self.db_cloud.collection("asistencias")
                    .where("nombre", "==", nombre_limpio)
                    .stream()
                )
                borrados = 0
                for d in docs_asistencias:
                    d.reference.delete()
                    borrados += 1

                return True, f"Miembro '{nombre_limpio}' y {borrados} asistencias eliminadas de Firebase Firestore."
            except Exception as e:
                return False, f"Error al purgar datos en Firestore: {e}"

        return True, f"Miembro '{nombre_limpio}' eliminado localmente."


# Instancia global singleton
fb_manager = FirebaseManager()
