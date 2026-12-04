"""
db.py - Conexión entre Flask y PostgreSQL (Colegio Fielding Bolivia)

Este archivo es el ÚNICO lugar del proyecto que sabe cómo conectarse
a la base de datos. Los demás archivos (app.py, módulos) solo llaman
a las funciones de aquí.
"""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# 1. Leer el archivo .env
# ---------------------------------------------------------------------------
# Buscamos el .env en la misma carpeta que este archivo, así funciona
# sin importar desde dónde se ejecute el programa.
# "utf-8-sig" evita problemas si Visual Studio guarda el archivo con BOM.
CARPETA_PROYECTO = Path(__file__).resolve().parent
load_dotenv(CARPETA_PROYECTO / ".env", encoding="utf-8-sig")

VARIABLES_REQUERIDAS = ["DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD"]


# ---------------------------------------------------------------------------
# 1b. Zona horaria de Bolivia
# ---------------------------------------------------------------------------
# PostgreSQL y Python deben "estar de acuerdo" en qué hora es. Bolivia usa
# GMT-4 TODO el año (no tiene horario de verano), así que la diferencia es fija.
#
#  - ZONA_HORARIA: nombre que entiende PostgreSQL. Cada conexión del sitio
#    la pide al conectarse (ver obtener_conexion), así CURRENT_TIMESTAMP, NOW()
#    y CURRENT_DATE dan la hora de Bolivia aunque el servidor esté en GMT.
#    Se puede cambiar en el .env (opcional): ZONA_HORARIA=America/La_Paz
#  - ZONA_BOLIVIA: lo mismo, pero para Python (fechas que calcula el sitio).
ZONA_HORARIA = os.getenv("ZONA_HORARIA", "America/La_Paz")
ZONA_BOLIVIA = timezone(timedelta(hours=-4), "BOT")


def ahora_bolivia():
    """
    Fecha y hora actual de Bolivia, SIN zona adjunta (naive), lista para
    guardarse en columnas TIMESTAMP como recibo.fecha_emision.
    Ej: datetime(2026, 12, 3, 17, 30, 5)
    """
    return datetime.now(ZONA_BOLIVIA).replace(tzinfo=None, microsecond=0)


def hoy_bolivia():
    """Fecha de hoy en Bolivia (sin importar la zona de la PC o del servidor)."""
    return ahora_bolivia().date()


def _leer_configuracion():
    """Devuelve un diccionario con los datos de conexión tomados del .env."""
    faltantes = [nombre for nombre in VARIABLES_REQUERIDAS if not os.getenv(nombre)]
    if faltantes:
        raise RuntimeError(
            "Faltan estas variables en el archivo .env: " + ", ".join(faltantes)
        )

    configuracion = {
        "host": os.getenv("DB_HOST"),
        "port": int(os.getenv("DB_PORT")),
        "dbname": os.getenv("DB_NAME"),
        "user": os.getenv("DB_USER"),
        "password": os.getenv("DB_PASSWORD"),
    }
    # OPCIONAL: bases en la nube (ej. Neon) exigen conexión cifrada → DB_SSLMODE=require
    # En tu PC no hace falta ponerla.
    if os.getenv("DB_SSLMODE"):
        configuracion["sslmode"] = os.getenv("DB_SSLMODE")
    return configuracion


# ---------------------------------------------------------------------------
# 2. Abrir una conexión
# ---------------------------------------------------------------------------
def obtener_conexion():
    """
    Abre y devuelve una conexión nueva a PostgreSQL.

    row_factory=dict_row hace que cada fila llegue como diccionario:
        {"id_estudiante": 1, "nombre_completo": "..."}
    en lugar de una tupla (1, "..."). Así es más fácil usarla en Jinja.

    options="-c TimeZone=..." le dice a PostgreSQL, SOLO para esta conexión,
    que use la hora de Bolivia. No cambia nada guardado ni la configuración
    del servidor; es como ponerse un reloj boliviano al entrar.
    """
    return psycopg.connect(
        **_leer_configuracion(),
        row_factory=dict_row,
        connect_timeout=5,
        options=f"-c TimeZone={ZONA_HORARIA}",
    )


# ---------------------------------------------------------------------------
# 3. Funciones de ayuda para LEER datos (SELECT)
# ---------------------------------------------------------------------------
# IMPORTANTE: los valores SIEMPRE van en "parametros", nunca pegados al SQL.
#   Bien: consultar_todos("SELECT * FROM estudiante WHERE ci = %s", (ci,))
#   Mal:  consultar_todos(f"SELECT * FROM estudiante WHERE ci = '{ci}'")
# La forma correcta evita la "inyección SQL".

def consultar_todos(sql, parametros=None):
    """Ejecuta un SELECT y devuelve una lista de filas (diccionarios)."""
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(sql, parametros)
            return cursor.fetchall()


def consultar_uno(sql, parametros=None):
    """Ejecuta un SELECT y devuelve solo la primera fila, o None si no hay."""
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(sql, parametros)
            return cursor.fetchone()


# ---------------------------------------------------------------------------
# 4. Prueba rápida (SOLO LECTURA, no modifica nada)
# ---------------------------------------------------------------------------
# Este bloque solo se ejecuta si corres "python db.py" directamente.
# Cuando app.py importe este archivo, esta parte NO se ejecuta.
if __name__ == "__main__":
    print("Probando conexión con PostgreSQL...")
    try:
        version = consultar_uno("SELECT version() AS version")
        print("Conectado a:", version["version"])

        base = consultar_uno("SELECT current_database() AS nombre")
        print("Base de datos:", base["nombre"])

        tablas = consultar_uno(
            "SELECT COUNT(*) AS total FROM information_schema.tables "
            "WHERE table_schema = %s AND table_type = %s",
            ("public", "BASE TABLE"),
        )
        print("Tablas encontradas:", tablas["total"], "(se esperan 19)")

        estudiantes = consultar_uno("SELECT COUNT(*) AS total FROM estudiante")
        print("Estudiantes registrados:", estudiantes["total"])

        # Comprobar que PostgreSQL y Python marcan la misma hora (Bolivia)
        reloj = consultar_uno(
            "SELECT current_setting('TimeZone') AS zona, LOCALTIMESTAMP(0) AS hora"
        )
        print("Zona horaria de la conexión:", reloj["zona"])
        print("Hora según PostgreSQL:", reloj["hora"])
        print("Hora según Python:    ", ahora_bolivia())

        print("\n¡Conexión exitosa!")
    except psycopg.OperationalError as error:
        print("\nNo se pudo conectar a PostgreSQL.")
        print("Revisa que PostgreSQL esté encendido y que los datos del .env sean correctos.")
        print("Detalle:", error)
    except RuntimeError as error:
        print("\nError de configuración:", error)
