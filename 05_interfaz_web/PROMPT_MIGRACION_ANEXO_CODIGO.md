# ANEXO: Código actual completo del proyecto (Colegio Fielding Bolivia)

> ⚠️ **DESACTUALIZADO (04/12/2026):** esta copia es del 02/12/2026 y solo cubre los pasos 1 a 4.
> El código actual (pasos 1 a 12) está en la carpeta `05_interfaz_web` y en el repositorio privado de GitHub.
> Se conserva solo como historial; no se lo pases a otra IA.

> Este es el segundo mensaje para la nueva IA. Contiene el contenido exacto de cada archivo al 2026-12-02.
> **No incluye el archivo `.env`** (tiene contraseñas reales). En su lugar va `.env.example`, que tiene los mismos nombres de variables.
> Los archivos vacíos (`_05_interfaz_web.py`, `templates/academico.html`, `cobros.html`, `reportes.html`) no se incluyen.

Lee todos los archivos antes de proponer cambios y respeta las reglas del primer mensaje.

---

## `05_interfaz_web/requirements.txt`

````text
Flask==3.0.3
psycopg[binary]==3.2.3
python-dotenv==1.0.1

````

---

## `05_interfaz_web/.env.example`

````text
DB_HOST=localhost
DB_PORT=5432
DB_NAME=bd_colegio_fielding
DB_USER=postgres
DB_PASSWORD=tu_clave_aqui
FLASK_SECRET_KEY=cambia-esta-clave-en-produccion

````

---

## `05_interfaz_web/db.py`

````python
"""
db.py - Conexión entre Flask y PostgreSQL (Colegio Fielding Bolivia)

Este archivo es el ÚNICO lugar del proyecto que sabe cómo conectarse
a la base de datos. Los demás archivos (app.py, módulos) solo llaman
a las funciones de aquí.
"""

import os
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


def _leer_configuracion():
    """Devuelve un diccionario con los datos de conexión tomados del .env."""
    faltantes = [nombre for nombre in VARIABLES_REQUERIDAS if not os.getenv(nombre)]
    if faltantes:
        raise RuntimeError(
            "Faltan estas variables en el archivo .env: " + ", ".join(faltantes)
        )

    return {
        "host": os.getenv("DB_HOST"),
        "port": int(os.getenv("DB_PORT")),
        "dbname": os.getenv("DB_NAME"),
        "user": os.getenv("DB_USER"),
        "password": os.getenv("DB_PASSWORD"),
    }


# ---------------------------------------------------------------------------
# 2. Abrir una conexión
# ---------------------------------------------------------------------------
def obtener_conexion():
    """
    Abre y devuelve una conexión nueva a PostgreSQL.

    row_factory=dict_row hace que cada fila llegue como diccionario:
        {"id_estudiante": 1, "nombre_completo": "..."}
    en lugar de una tupla (1, "..."). Así es más fácil usarla en Jinja.
    """
    return psycopg.connect(
        **_leer_configuracion(),
        row_factory=dict_row,
        connect_timeout=5,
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

        print("\n¡Conexión exitosa!")
    except psycopg.OperationalError as error:
        print("\nNo se pudo conectar a PostgreSQL.")
        print("Revisa que PostgreSQL esté encendido y que los datos del .env sean correctos.")
        print("Detalle:", error)
    except RuntimeError as error:
        print("\nError de configuración:", error)

````

---

## `05_interfaz_web/auth.py`

````python
"""
auth.py - Inicio de sesión, cierre de sesión y permisos por rol.

Aquí viven:
  1. El "Blueprint" auth: un grupo de rutas (/login y /logout).
  2. cargar_usuario(): en CADA visita averigua quién está conectado.
  3. Los "candados" para proteger rutas:
        @login_requerido              -> hay que haber iniciado sesión
        @rol_requerido("Direccion")   -> además, hay que tener ese rol
"""

from functools import wraps

from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from db import consultar_uno

# Un Blueprint es como un "módulo" de rutas que luego se registra en app.py.
bp = Blueprint("auth", __name__)

# Hash de relleno: se usa cuando el username no existe, para que la respuesta
# tarde lo mismo que con un usuario real (así no se puede adivinar qué
# usernames existen midiendo el tiempo).
_HASH_DE_RELLENO = generate_password_hash("contraseña-de-relleno")


# ---------------------------------------------------------------------------
# 1. ¿Quién está conectado?  (se ejecuta antes de CADA ruta)
# ---------------------------------------------------------------------------
@bp.before_app_request
def cargar_usuario():
    """
    La sesión solo guarda el id_usuario. Con él buscamos en la base el
    nombre y el ROL actuales, y los dejamos en g.usuario.
    ("g" es una cajita que Flask vacía al terminar cada visita.)
    """
    g.usuario = None
    id_usuario = session.get("id_usuario")
    if id_usuario is None:
        return

    g.usuario = consultar_uno(
        """
        SELECT id_usuario, username, nombre_completo AS nombre, rol
        FROM usuario
        WHERE id_usuario = %s
        """,
        (id_usuario,),
    )
    if g.usuario is None:
        # El usuario fue borrado de la base: cerramos su sesión.
        session.clear()


@bp.app_context_processor
def usuario_para_plantillas():
    """Hace que TODAS las plantillas reciban la variable 'usuario'."""
    return {"usuario": g.get("usuario")}


# ---------------------------------------------------------------------------
# 2. Candados (decoradores) para proteger rutas
# ---------------------------------------------------------------------------
def login_requerido(vista):
    """Si nadie inició sesión, lo manda a la página de login."""
    @wraps(vista)
    def vista_protegida(*args, **kwargs):
        if g.usuario is None:
            return redirect(url_for("auth.login"))
        return vista(*args, **kwargs)
    return vista_protegida


def rol_requerido(*roles_permitidos):
    """
    Exige haber iniciado sesión Y tener uno de los roles indicados.
    Ejemplo:  @rol_requerido("Direccion", "Secretaria_Caja")
    Si el rol no está permitido, responde 403 (Prohibido).
    """
    def decorador(vista):
        @wraps(vista)
        def vista_protegida(*args, **kwargs):
            if g.usuario is None:
                return redirect(url_for("auth.login"))
            if g.usuario["rol"] not in roles_permitidos:
                abort(403)
            return vista(*args, **kwargs)
        return vista_protegida
    return decorador


# ---------------------------------------------------------------------------
# 3. Rutas: /login y /logout
# ---------------------------------------------------------------------------
@bp.route("/login", methods=["GET", "POST"])
def login():
    # Si ya inició sesión, no tiene sentido mostrar el login otra vez.
    if g.usuario is not None:
        return redirect(url_for("inicio"))

    username = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        contrasena = request.form.get("contrasena", "")

        usuario = consultar_uno(
            "SELECT id_usuario, password_hash FROM usuario WHERE username = %s",
            (username,),
        )
        hash_guardado = usuario["password_hash"] if usuario else _HASH_DE_RELLENO
        contrasena_correcta = check_password_hash(hash_guardado, contrasena)

        if usuario and contrasena_correcta:
            session.clear()  # empezamos una sesión limpia
            session["id_usuario"] = usuario["id_usuario"]
            return redirect(url_for("inicio"))

        # Mensaje genérico: no decimos si falló el usuario o la contraseña.
        flash("Usuario o contraseña incorrectos.", "error")
        return render_template("login.html", username=username), 401

    return render_template("login.html", username=username)


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Cerraste sesión correctamente.", "exito")
    return redirect(url_for("auth.login"))

````

---

## `05_interfaz_web/app.py`

````python
"""
app.py - Punto de inicio del sitio web (Colegio Fielding Bolivia)

Aquí se crea la aplicación Flask, se "enchufan" los módulos (Blueprints)
y se definen las RUTAS principales.
"""

import os

from flask import Flask, g, jsonify, render_template

# Al importar db.py también se carga el archivo .env (load_dotenv está allí).
from db import consultar_todos, consultar_uno
from auth import bp as auth_bp, login_requerido

# ---------------------------------------------------------------------------
# 1. Crear la aplicación
# ---------------------------------------------------------------------------
app = Flask(__name__)

# La SECRET_KEY firma la "sesión" (la cookie que recuerda quién inició sesión).
# Se lee del .env: nunca se escribe directamente en el código.
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY")
if not app.config["SECRET_KEY"]:
    raise RuntimeError("Falta FLASK_SECRET_KEY en el archivo .env")

# Cookie de sesión más segura:
#  - HTTPONLY: JavaScript no puede leerla (protege contra robo de sesión).
#  - SAMESITE="Lax": otros sitios no pueden usar tu sesión en formularios.
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# "Enchufamos" el módulo de login (rutas /login y /logout).
app.register_blueprint(auth_bp)


def gestion_activa():
    """Devuelve el año de la gestión activa (ej. 2026) o None."""
    fila = consultar_uno(
        "SELECT anio FROM gestion WHERE estado = %s ORDER BY anio DESC LIMIT 1",
        ("Activa",),
    )
    return fila["anio"] if fila else None


# ---------------------------------------------------------------------------
# 2. Datos del dashboard: una función por rol (solo LECTURA)
# ---------------------------------------------------------------------------
# Cada función devuelve un diccionario con los nombres que espera
# dashboard.html (ver el comentario al inicio de esa plantilla).

def _deudores(limite=5):
    """Estudiantes con saldo pendiente, usando tu vista vw_estado_cuenta_estudiantes."""
    return consultar_todos(
        """
        SELECT estudiante, curso, tutor, telefono_tutor, saldo_pendiente_bs
        FROM vw_estado_cuenta_estudiantes
        WHERE saldo_pendiente_bs > 0
        ORDER BY saldo_pendiente_bs DESC
        LIMIT %s
        """,
        (limite,),
    )


def _por_cobrar():
    """Total que falta cobrar y cuántos cargos tienen saldo."""
    return consultar_uno(
        """
        SELECT COALESCE(SUM(saldo_pendiente), 0) AS total, COUNT(*) AS cargos
        FROM cargo_estudiante
        WHERE saldo_pendiente > 0 AND estado <> %s
        """,
        ("No_Exigible",),
    )


def _periodos():
    return consultar_todos(
        "SELECT nombre, estado, fecha_inicio, fecha_fin FROM periodo ORDER BY numero_periodo"
    )


def datos_direccion(usuario):
    resumen = consultar_uno(
        """
        SELECT
            (SELECT COUNT(*) FROM inscripcion WHERE estado = %s) AS estudiantes_activos,
            (SELECT COUNT(*) FROM estudiante)                   AS estudiantes_total,
            (SELECT COALESCE(SUM(total_recibo), 0) FROM recibo) AS recaudado,
            (SELECT COUNT(*) FROM recibo)                       AS recibos_emitidos,
            (SELECT COUNT(*) FROM docente)                      AS docentes,
            (SELECT COUNT(*) FROM materia)                      AS materias
        """,
        ("Activo",),
    )
    por_cobrar = _por_cobrar()
    inscritos_por_nivel = consultar_todos(
        """
        SELECT n.nombre AS nivel, COUNT(i.id_inscripcion) AS total
        FROM nivel n
        LEFT JOIN grado g       ON g.id_nivel = n.id_nivel
        LEFT JOIN paralelo p    ON p.id_grado = g.id_grado
        LEFT JOIN inscripcion i ON i.id_paralelo = p.id_paralelo AND i.estado = %s
        GROUP BY n.id_nivel, n.nombre
        ORDER BY n.id_nivel
        """,
        ("Activo",),
    )
    return {
        **resumen,  # copia todas las columnas de "resumen" en este diccionario
        "por_cobrar": por_cobrar["total"],
        "cargos_con_saldo": por_cobrar["cargos"],
        "inscritos_por_nivel": inscritos_por_nivel,
        "periodos": _periodos(),
        "deudores": _deudores(),
    }


def datos_secretaria(usuario):
    hoy = consultar_uno(
        """
        SELECT COALESCE(SUM(total_recibo), 0) AS total, COUNT(*) AS cantidad
        FROM recibo
        WHERE fecha_emision::date = CURRENT_DATE
        """
    )
    por_cobrar = _por_cobrar()
    atrasados = consultar_uno(
        "SELECT COUNT(*) AS cantidad FROM cargo_estudiante WHERE estado = %s",
        ("Atrasado",),
    )
    ultimos_recibos = consultar_todos(
        """
        SELECT r.numero_recibo, t.nombre_completo AS tutor, r.fecha_emision,
               r.metodo_pago, r.total_recibo
        FROM recibo r
        JOIN tutor t ON t.id_tutor = r.id_tutor
        ORDER BY r.fecha_emision DESC
        LIMIT %s
        """,
        (5,),
    )
    metodos_pago = consultar_todos(
        """
        SELECT metodo_pago, COUNT(*) AS cantidad, SUM(total_recibo) AS total
        FROM recibo
        GROUP BY metodo_pago
        ORDER BY total DESC
        """
    )
    return {
        "recaudado_hoy": hoy["total"],
        "recibos_hoy": hoy["cantidad"],
        "por_cobrar": por_cobrar["total"],
        "cargos_con_saldo": por_cobrar["cargos"],
        "cargos_atrasados": atrasados["cantidad"],
        "ultimos_recibos": ultimos_recibos,
        "metodos_pago": metodos_pago,
        "deudores": _deudores(),
    }


def datos_docente(usuario):
    # Solo las materias del docente que inició sesión (%s = su id_usuario).
    asignaciones = consultar_todos(
        """
        SELECT m.nombre AS materia,
               g.nombre || ' ' || p.letra AS curso,
               am.horas_semanales,
               (SELECT COUNT(*) FROM inscripcion i
                 WHERE i.id_paralelo = am.id_paralelo AND i.estado = %s) AS estudiantes
        FROM asignacion_materia am
        JOIN docente d  ON d.id_docente  = am.id_docente
        JOIN materia m  ON m.id_materia  = am.id_materia
        JOIN paralelo p ON p.id_paralelo = am.id_paralelo
        JOIN grado g    ON g.id_grado    = p.id_grado
        WHERE d.id_usuario = %s
        ORDER BY g.id_grado, m.nombre
        """,
        ("Activo", usuario["id_usuario"]),
    )
    return {
        "asignaciones": asignaciones,
        "total_estudiantes": sum(a["estudiantes"] for a in asignaciones),
        "horas_semanales": sum(a["horas_semanales"] or 0 for a in asignaciones),
        "periodos": _periodos(),
    }


# Qué función usar para cada rol
DATOS_POR_ROL = {
    "Direccion": datos_direccion,
    "Secretaria_Caja": datos_secretaria,
    "Docente": datos_docente,
}


# ---------------------------------------------------------------------------
# 3. Ruta que devuelve una PÁGINA: el dashboard
# ---------------------------------------------------------------------------
@app.route("/")
@login_requerido          # ← candado: sin sesión, te manda a /login
def inicio():
    # g.usuario lo llenó auth.py con el usuario que inició sesión.
    datos = DATOS_POR_ROL[g.usuario["rol"]](g.usuario)
    # "usuario" llega solo a la plantilla gracias a auth.py (context_processor).
    return render_template("dashboard.html", datos=datos, gestion=gestion_activa())


# ---------------------------------------------------------------------------
# 4. Ruta que devuelve DATOS (una API en formato JSON)
# ---------------------------------------------------------------------------
@app.route("/api/resumen")
@login_requerido
def api_resumen():
    # Una sola consulta con varios conteos. Solo LEE datos.
    # El estado 'Activo' va como parámetro (%s), nunca pegado al texto SQL.
    resumen = consultar_uno(
        """
        SELECT
            (SELECT COUNT(*) FROM estudiante)                   AS estudiantes,
            (SELECT COUNT(*) FROM docente)                      AS docentes,
            (SELECT COUNT(*) FROM materia)                      AS materias,
            (SELECT COUNT(*) FROM inscripcion WHERE estado = %s) AS inscripciones_activas
        """,
        ("Activo",),
    )
    # jsonify convierte el diccionario de Python en JSON para el navegador.
    return jsonify(resumen)


# ---------------------------------------------------------------------------
# 5. Páginas de error con el diseño del colegio
# ---------------------------------------------------------------------------
@app.errorhandler(403)
def sin_permiso(error):
    return render_template("errores/403.html"), 403


@app.errorhandler(404)
def no_encontrada(error):
    return render_template("errores/404.html"), 404


# ---------------------------------------------------------------------------
# 6. Arrancar el servidor de desarrollo
# ---------------------------------------------------------------------------
# debug=True: se reinicia solo al guardar cambios y muestra errores detallados.
# SOLO para tu PC; nunca se usa así en un servidor real.
if __name__ == "__main__":
    app.run(debug=True)

````

---

## `05_interfaz_web/asignar_contrasena.py`

````python
"""
asignar_contrasena.py - Pone una contraseña REAL (con hash) a un usuario.

⚠ ESTE PROGRAMA MODIFICA LA BASE DE DATOS:
   solo cambia la columna "password_hash" del usuario que elijas.
   No toca nombres, roles ni ningún otro dato.

Cómo usarlo (desde la terminal, en la carpeta 05_interfaz_web):
    env\\Scripts\\python asignar_contrasena.py

La contraseña:
  - no se muestra en pantalla mientras la escribes,
  - no se guarda en ningún archivo,
  - en la base solo se guarda su HASH (no se puede "des-hashear").
"""

from getpass import getpass

from werkzeug.security import generate_password_hash

from db import consultar_todos, consultar_uno, obtener_conexion

LARGO_MINIMO = 8


def listar_usuarios():
    """Devuelve los usuarios del sistema (sin mostrar sus hashes)."""
    return consultar_todos(
        "SELECT username, nombre_completo, rol FROM usuario ORDER BY rol, username"
    )


def buscar_usuario(username):
    """Devuelve el usuario con ese username, o None si no existe."""
    return consultar_uno(
        "SELECT id_usuario, username, nombre_completo, rol FROM usuario WHERE username = %s",
        (username,),
    )


def guardar_hash(id_usuario, password_hash):
    """
    Guarda el hash en la base de datos.
    El "with" confirma el cambio (COMMIT) si todo sale bien,
    o lo deshace (ROLLBACK) si ocurre un error.
    """
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                "UPDATE usuario SET password_hash = %s WHERE id_usuario = %s",
                (password_hash, id_usuario),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("No se actualizó exactamente 1 usuario; se canceló el cambio.")


def pedir_contrasena():
    """Pide la contraseña dos veces, sin mostrarla. Devuelve None si no es válida."""
    clave = getpass(f"Nueva contraseña (mínimo {LARGO_MINIMO} caracteres, no se verá): ")
    if len(clave) < LARGO_MINIMO:
        print(f"  ✗ Muy corta. Debe tener al menos {LARGO_MINIMO} caracteres.")
        return None
    if clave.strip() != clave:
        print("  ✗ No debe empezar ni terminar con espacios.")
        return None
    repetida = getpass("Repite la contraseña: ")
    if clave != repetida:
        print("  ✗ Las contraseñas no coinciden.")
        return None
    return clave


def main():
    print("=" * 62)
    print(" Asignar contraseña a un usuario - Colegio Fielding Bolivia")
    print("=" * 62)

    while True:
        print("\nUsuarios del sistema:")
        for u in listar_usuarios():
            print(f"  - {u['username']:<22} {u['rol']:<16} {u['nombre_completo']}")

        username = input("\nEscribe el username (o deja vacío para salir): ").strip()
        if not username:
            print("Listo. ¡Hasta luego!")
            break

        usuario = buscar_usuario(username)
        if usuario is None:
            print("  ✗ Ese username no existe. Revisa cómo está escrito.")
            continue

        print(f"\nUsuario: {usuario['nombre_completo']} ({usuario['rol']})")
        clave = pedir_contrasena()
        if clave is None:
            continue

        confirmar = input(f"¿Guardar la nueva contraseña de '{username}'? (s/n): ").strip().lower()
        if confirmar != "s":
            print("  Cancelado. No se modificó nada.")
            continue

        guardar_hash(usuario["id_usuario"], generate_password_hash(clave))
        print(f"  ✓ Contraseña guardada para '{username}'.")


# Solo se ejecuta si corres este archivo directamente.
if __name__ == "__main__":
    main()

````

---

## `05_interfaz_web/static/js/tailwind.config.js`

````javascript
// Colores del árbol del logo del Colegio Fielding Bolivia.
// Este archivo lo comparten todas las plantillas (base.html y login.html),
// así los colores se definen en UN solo lugar.
// Se carga DESPUÉS de https://cdn.tailwindcss.com
tailwind.config = {
    theme: {
        extend: {
            colors: {
                verde: { claro: '#E8F3E8', DEFAULT: '#2E7D32', medio: '#24632A', oscuro: '#1B3A1D' },
                sol:   { claro: '#FFF6D1', DEFAULT: '#F9D857', oscuro: '#B89A1E' },
                hoja:  { claro: '#F2F3EE', DEFAULT: '#C5C9B8' },
                tinta: '#4D4D4D'
            },
            fontFamily: { sans: ['Segoe UI', 'system-ui', 'sans-serif'] }
        }
    }
};

````

---

## `05_interfaz_web/templates/base.html`

````html+jinja
<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{% block titulo %}Inicio{% endblock %} · Colegio Fielding Bolivia</title>

    {# ------------------------------------------------------------------
       Tailwind CSS (CDN) y los colores del árbol del logo.
       Así podemos escribir clases como bg-verde, text-sol, bg-hoja...
       ------------------------------------------------------------------ #}
    <script src="https://cdn.tailwindcss.com"></script>
    <script src="{{ url_for('static', filename='js/tailwind.config.js') }}"></script>

    {# Íconos (Lucide): se usan así: <i data-lucide="users"></i> #}
    <script src="https://unpkg.com/lucide@latest"></script>

    <style>
        /* Barra de desplazamiento delgada y discreta para el menú lateral */
        .barra-fina { scrollbar-width: thin; scrollbar-color: rgba(255,255,255,.25) transparent; }
    </style>
</head>

{# ----------------------------------------------------------------------
   DATOS QUE ESTA PLANTILLA RECIBE DESDE FLASK:
     usuario = el usuario que inició sesión (lo envía auth.py automáticamente)
               {"nombre": "...", "rol": "Direccion" | "Secretaria_Caja" | "Docente"}
     gestion = 2026   (opcional)
   ---------------------------------------------------------------------- #}
{% set usuario = usuario or {"nombre": "Invitado", "rol": ""} %}

{% set nombres_rol = {
    "Direccion": "Dirección",
    "Secretaria_Caja": "Secretaría / Caja",
    "Docente": "Docente"
} %}

{# ----------------------------------------------------------------------
   MENÚ LATERAL: cada opción dice qué roles pueden verla.
   OJO: ocultar un enlace NO es seguridad. Cada ruta se protege además
   en Python con @login_requerido o @rol_requerido (ver auth.py).
   ---------------------------------------------------------------------- #}
{% set menu = [
    {"seccion": "Principal", "opciones": [
        {"texto": "Dashboard",      "url": "/",               "icono": "layout-dashboard", "roles": ["Direccion", "Secretaria_Caja", "Docente"]}
    ]},
    {"seccion": "Gestión escolar", "opciones": [
        {"texto": "Estudiantes",    "url": "/estudiantes",    "icono": "users",            "roles": ["Direccion", "Secretaria_Caja"]},
        {"texto": "Inscripciones",  "url": "/inscripciones",  "icono": "clipboard-list",   "roles": ["Direccion", "Secretaria_Caja"]}
    ]},
    {"seccion": "Caja", "opciones": [
        {"texto": "Cobros",         "url": "/cobros",         "icono": "wallet",           "roles": ["Direccion", "Secretaria_Caja"]},
        {"texto": "Recibos",        "url": "/recibos",        "icono": "receipt",          "roles": ["Direccion", "Secretaria_Caja"]}
    ]},
    {"seccion": "Académico", "opciones": [
        {"texto": "Docentes",       "url": "/docentes",       "icono": "graduation-cap",   "roles": ["Direccion"]},
        {"texto": "Materias",       "url": "/materias",       "icono": "book-open",        "roles": ["Direccion"]},
        {"texto": "Calificaciones", "url": "/calificaciones", "icono": "pencil-line",      "roles": ["Direccion", "Docente"]},
        {"texto": "Asistencia",     "url": "/asistencia",     "icono": "calendar-check",   "roles": ["Direccion", "Docente"]}
    ]},
    {"seccion": "Informes", "opciones": [
        {"texto": "Reportes",       "url": "/reportes",       "icono": "file-text",        "roles": ["Direccion", "Secretaria_Caja"]}
    ]}
] %}

<body class="min-h-screen bg-hoja-claro font-sans text-tinta">
<div class="flex min-h-screen gap-4 lg:p-4">

    {# ================= MENÚ LATERAL ================= #}
    <aside id="menu-lateral"
           class="fixed inset-y-0 left-0 z-40 flex w-64 -translate-x-full flex-col bg-gradient-to-b from-verde via-verde-medio to-verde-oscuro text-white shadow-xl transition-transform duration-200 lg:sticky lg:top-4 lg:h-[calc(100vh-2rem)] lg:translate-x-0 lg:rounded-3xl">

        {# Logo dentro de una "píldora" clara, como en los diseños de referencia #}
        <a href="/" class="mx-4 mt-4 block overflow-hidden rounded-2xl bg-[#F7F7F7] p-1 shadow-md">
            <img src="{{ url_for('static', filename='img/logo_fielding.jpg') }}"
                 alt="Logo Colegio Fielding Bolivia" class="h-28 w-full scale-110 object-contain">
        </a>

        {# Rol del usuario #}
        {% if usuario.rol %}
        <div class="mx-4 mt-4 flex items-center gap-2 rounded-xl bg-white/10 px-3 py-2 text-xs">
            <i data-lucide="shield-check" class="h-4 w-4 text-sol"></i>
            <span>{{ nombres_rol.get(usuario.rol, usuario.rol) }}</span>
        </div>
        {% endif %}

        {# Opciones del menú, filtradas según el rol #}
        <nav class="barra-fina mt-2 flex-1 overflow-y-auto px-3 pb-4">
            {% for grupo in menu %}
                {# Guardamos en "visibles" solo las opciones permitidas para este rol #}
                {% set visibles = [] %}
                {% for opcion in grupo.opciones if usuario.rol in opcion.roles %}
                    {% set _ = visibles.append(opcion) %}
                {% endfor %}
                {% if visibles %}
                    <p class="mb-1 mt-3 px-3 text-[11px] font-semibold uppercase tracking-wider text-white/50">{{ grupo.seccion }}</p>
                    {% for opcion in visibles %}
                        {% set activa = request.path == opcion.url or (opcion.url != "/" and request.path.startswith(opcion.url)) %}
                        <a href="{{ opcion.url }}"
                           class="mb-0.5 flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition
                                  {{ 'bg-sol font-semibold text-verde-oscuro shadow-md' if activa else 'text-white/85 hover:bg-white/10 hover:text-white' }}">
                            <i data-lucide="{{ opcion.icono }}" class="h-5 w-5"></i>
                            {{ opcion.texto }}
                        </a>
                    {% endfor %}
                {% endif %}
            {% endfor %}
        </nav>

        {# Cerrar sesión: es un formulario POST (no un enlace) para que
           ninguna otra página pueda cerrarte la sesión con un simple link. #}
        {% if usuario.rol %}
        <form method="post" action="{{ url_for('auth.logout') }}" class="border-t border-white/10 p-3">
            <button type="submit" class="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm text-white/85 transition hover:bg-white/10">
                <i data-lucide="log-out" class="h-5 w-5"></i>
                Cerrar sesión
            </button>
        </form>
        {% endif %}
    </aside>

    {# Fondo oscuro detrás del menú en celulares #}
    <div id="fondo-menu" class="fixed inset-0 z-30 hidden bg-black/40 lg:hidden"></div>

    {# ================= ÁREA PRINCIPAL ================= #}
    <div class="flex min-w-0 flex-1 flex-col">

        {# Encabezado superior #}
        <header class="flex items-center gap-3 px-4 py-4 lg:px-2">
            <button id="boton-menu" class="rounded-xl bg-white p-2 shadow-sm lg:hidden" aria-label="Abrir menú">
                <i data-lucide="menu" class="h-5 w-5"></i>
            </button>

            <div class="min-w-0 flex-1">
                <h1 class="truncate text-xl font-bold text-verde-oscuro sm:text-2xl">
                    {% block encabezado %}Hola, {{ usuario.nombre }}{% endblock %}
                </h1>
                <p class="truncate text-sm text-tinta/70">{% block subtitulo %}Sistema de Gestión Académica, Inscripciones y Cobros{% endblock %}</p>
            </div>

            {% if gestion %}
            <span class="hidden items-center gap-1 rounded-full bg-sol-claro px-3 py-1 text-xs font-semibold text-sol-oscuro sm:flex">
                <i data-lucide="calendar" class="h-4 w-4"></i> Gestión {{ gestion }}
            </span>
            {% endif %}

            {# Menú del usuario (se abre con clic) #}
            {% if usuario.rol %}
            <div class="relative">
                <button id="boton-usuario" class="flex items-center gap-2 rounded-full bg-white py-1 pl-1 pr-3 shadow-sm transition hover:shadow">
                    <span class="flex h-8 w-8 items-center justify-center rounded-full bg-verde text-sm font-bold text-white">
                        {{ usuario.nombre[:1] | upper }}
                    </span>
                    <span class="hidden text-sm font-medium sm:block">{{ usuario.nombre }}</span>
                    <i data-lucide="chevron-down" class="h-4 w-4"></i>
                </button>
                <div id="menu-usuario" class="absolute right-0 z-50 mt-2 hidden w-56 rounded-2xl bg-white p-2 shadow-xl ring-1 ring-black/5">
                    <div class="px-3 py-2">
                        <p class="text-sm font-semibold">{{ usuario.nombre }}</p>
                        <p class="text-xs text-tinta/60">{{ nombres_rol.get(usuario.rol, "Sin rol") }}</p>
                    </div>
                    <hr class="my-1 border-hoja-claro">
                    <form method="post" action="{{ url_for('auth.logout') }}">
                        <button type="submit" class="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-sm hover:bg-hoja-claro">
                            <i data-lucide="log-out" class="h-4 w-4"></i> Cerrar sesión
                        </button>
                    </form>
                </div>
            </div>
            {% endif %}
        </header>

        {# Mensajes de aviso (ej. "Estudiante guardado") que enviará Flask #}
        {% with mensajes = get_flashed_messages(with_categories=true) %}
            {% if mensajes %}
            <div class="space-y-2 px-4 lg:px-2">
                {% for categoria, texto in mensajes %}
                    <div class="rounded-2xl px-4 py-3 text-sm shadow-sm
                                {{ 'bg-red-50 text-red-700' if categoria == 'error' else 'bg-verde-claro text-verde-oscuro' }}">
                        {{ texto }}
                    </div>
                {% endfor %}
            </div>
            {% endif %}
        {% endwith %}

        {# Aquí cada página pone su propio contenido #}
        <main class="flex-1 px-4 pb-6 pt-2 lg:px-2">
            {% block contenido %}{% endblock %}
        </main>
    </div>
</div>

{# ================= INTERACCIONES (JavaScript) ================= #}
<script>
    // Dibuja los íconos <i data-lucide="...">
    lucide.createIcons();

    // Abrir / cerrar el menú lateral en celulares
    const menuLateral = document.getElementById('menu-lateral');
    const fondoMenu = document.getElementById('fondo-menu');
    function alternarMenu() {
        menuLateral.classList.toggle('-translate-x-full');
        fondoMenu.classList.toggle('hidden');
    }
    document.getElementById('boton-menu').addEventListener('click', alternarMenu);
    fondoMenu.addEventListener('click', alternarMenu);

    // Abrir / cerrar el menú del usuario; se cierra al hacer clic afuera
    const botonUsuario = document.getElementById('boton-usuario');
    const menuUsuario = document.getElementById('menu-usuario');
    if (botonUsuario) {  // solo existe si hay alguien con sesión iniciada
        botonUsuario.addEventListener('click', (evento) => {
            evento.stopPropagation();
            menuUsuario.classList.toggle('hidden');
        });
        document.addEventListener('click', () => menuUsuario.classList.add('hidden'));
    }
</script>
{% block scripts %}{% endblock %}
</body>
</html>

````

---

## `05_interfaz_web/templates/dashboard.html`

````html+jinja
{% extends "base.html" %}
{# ==========================================================================
   dashboard.html - Página de inicio. Muestra algo distinto según el rol.

   "extends" significa: usa base.html (menú, encabezado) y rellena sus huecos.

   DATOS QUE ESPERA RECIBIR DESDE app.py (en el diccionario "datos"):
   - Dirección:  estudiantes_activos, estudiantes_total, por_cobrar,
                 cargos_con_saldo, recaudado, recibos_emitidos, docentes,
                 materias, inscritos_por_nivel, periodos, deudores
   - Secretaría: recaudado_hoy, recibos_hoy, por_cobrar, cargos_con_saldo,
                 cargos_atrasados, ultimos_recibos, metodos_pago, deudores
   - Docente:    asignaciones, total_estudiantes, horas_semanales, periodos
   ========================================================================== #}

{% block titulo %}Dashboard{% endblock %}

{% block contenido %}

{# --------------------------------------------------------------------------
   MACROS: son como "funciones" de Jinja. Escribimos el diseño de una tarjeta
   una sola vez y la reutilizamos con distintos datos.
   -------------------------------------------------------------------------- #}

{# Formato boliviano de dinero: 4229.8 -> "Bs 4.229,80" #}
{% macro bs(monto) -%}
    Bs {{ "{:,.2f}".format(monto or 0).replace(",", "X").replace(".", ",").replace("X", ".") }}
{%- endmacro %}

{# Tarjeta grande de color, como las de los diseños de referencia #}
{% macro tarjeta_destacada(titulo, valor, detalle, icono, estilo, enlace=None, texto_enlace=None) %}
    {% set estilos = {
        "verde":  "from-verde to-verde-medio text-white shadow-verde/30",
        "sol":    "from-sol to-[#F2C94C] text-verde-oscuro shadow-sol/40",
        "oscuro": "from-verde-medio to-verde-oscuro text-white shadow-verde-oscuro/30"
    } %}
    <div class="relative overflow-hidden rounded-3xl bg-gradient-to-br p-6 shadow-lg {{ estilos[estilo] }}">
        <i data-lucide="{{ icono }}" class="absolute -right-4 -top-4 h-32 w-32 opacity-15"></i>
        <p class="text-sm font-medium opacity-90">{{ titulo }}</p>
        <p class="mt-2 text-3xl font-bold tracking-tight">{{ valor }}</p>
        <p class="mt-1 text-sm opacity-80">{{ detalle }}</p>
        {% if enlace %}
        <a href="{{ enlace }}"
           class="mt-4 inline-flex items-center gap-1 rounded-lg border border-current px-3 py-1 text-xs font-semibold opacity-90 transition hover:opacity-100">
            {{ texto_enlace }} <i data-lucide="arrow-right" class="h-3 w-3"></i>
        </a>
        {% endif %}
    </div>
{% endmacro %}

{# Panel blanco con título, para tablas y listas.
   Se usa con {% call panel(...) %} contenido {% endcall %}:
   lo que va entre call y endcall aparece donde dice caller(). #}
{% macro panel(titulo, icono, clases="") %}
    <section class="rounded-3xl bg-white p-6 shadow-sm {{ clases }}">
        <h2 class="mb-4 flex items-center gap-2 text-base font-semibold text-verde-oscuro">
            <i data-lucide="{{ icono }}" class="h-5 w-5 text-verde"></i> {{ titulo }}
        </h2>
        {{ caller() }}
    </section>
{% endmacro %}

{# Etiqueta de estado de un trimestre #}
{% macro etiqueta_estado(estado) %}
    <span class="rounded-full px-2.5 py-0.5 text-xs font-semibold
                 {{ 'bg-verde-claro text-verde' if estado == 'Abierto' else 'bg-hoja-claro text-tinta/70' }}">
        {{ estado }}
    </span>
{% endmacro %}

{# Lista de trimestres (la usan Dirección y Docente) #}
{% macro lista_periodos(periodos) %}
    {% call panel("Trimestres", "calendar-range") %}
        <ul class="space-y-3">
            {% for p in periodos %}
            <li class="flex items-center justify-between gap-2">
                <div>
                    <p class="text-sm font-medium">{{ p.nombre }}</p>
                    <p class="text-xs text-tinta/60">{{ p.fecha_inicio.strftime('%d/%m') }} – {{ p.fecha_fin.strftime('%d/%m/%Y') }}</p>
                </div>
                {{ etiqueta_estado(p.estado) }}
            </li>
            {% endfor %}
        </ul>
    {% endcall %}
{% endmacro %}

{# Tabla de estudiantes con deuda (la usan Dirección y Secretaría) #}
{% macro tabla_deudores(deudores) %}
    {% if deudores %}
    <div class="overflow-x-auto">
        <table class="w-full text-left text-sm">
            <thead>
                <tr class="border-b border-hoja-claro text-xs uppercase tracking-wide text-tinta/50">
                    <th class="py-2 pr-4 font-semibold">Estudiante</th>
                    <th class="py-2 pr-4 font-semibold">Curso</th>
                    <th class="py-2 pr-4 font-semibold">Tutor</th>
                    <th class="py-2 text-right font-semibold">Saldo</th>
                </tr>
            </thead>
            <tbody>
                {% for d in deudores %}
                <tr class="border-b border-hoja-claro last:border-0 hover:bg-hoja-claro/60">
                    <td class="py-3 pr-4 font-medium">{{ d.estudiante }}</td>
                    <td class="py-3 pr-4 text-tinta/70">{{ d.curso }}</td>
                    <td class="py-3 pr-4 text-tinta/70">{{ d.tutor }}<br><span class="text-xs">{{ d.telefono_tutor }}</span></td>
                    <td class="py-3 text-right font-semibold text-red-600">{{ bs(d.saldo_pendiente_bs) }}</td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
    </div>
    {% else %}
        <p class="rounded-2xl bg-verde-claro p-4 text-sm text-verde-oscuro">¡Excelente! No hay estudiantes con saldo pendiente.</p>
    {% endif %}
{% endmacro %}


{# ==========================================================================
   VISTA DE DIRECCIÓN: resumen general del colegio
   ========================================================================== #}
{% if usuario.rol == "Direccion" %}

    <div class="grid gap-5 md:grid-cols-3">
        {{ tarjeta_destacada("Estudiantes activos", datos.estudiantes_activos,
                             "de " ~ datos.estudiantes_total ~ " registrados", "users", "verde",
                             "/estudiantes", "Ver estudiantes") }}
        {{ tarjeta_destacada("Por cobrar", bs(datos.por_cobrar),
                             datos.cargos_con_saldo ~ " cargos con saldo", "wallet", "sol",
                             "/cobros", "Ir a cobros") }}
        {{ tarjeta_destacada("Recaudado en la gestión", bs(datos.recaudado),
                             datos.recibos_emitidos ~ " recibos emitidos", "trending-up", "oscuro",
                             "/reportes", "Ver reportes") }}
    </div>

    <div class="mt-6 grid items-start gap-5 lg:grid-cols-3">
        {% call panel("Estudiantes con saldo pendiente", "circle-alert", "lg:col-span-2") %}
            {{ tabla_deudores(datos.deudores) }}
        {% endcall %}

        <div class="space-y-5">
            {% call panel("Inscritos por nivel", "chart-column") %}
                {% set total_nivel = datos.inscritos_por_nivel | sum(attribute="total") %}
                <div class="space-y-4">
                    {% for n in datos.inscritos_por_nivel %}
                    {% set porcentaje = (n.total * 100 / total_nivel) | round | int if total_nivel else 0 %}
                    <div>
                        <div class="mb-1 flex justify-between text-sm">
                            <span>{{ n.nivel }}</span>
                            <span class="font-semibold">{{ n.total }}</span>
                        </div>
                        <div class="h-2.5 rounded-full bg-hoja-claro">
                            <div class="h-2.5 rounded-full bg-verde" style="width: {{ porcentaje }}%"></div>
                        </div>
                    </div>
                    {% endfor %}
                </div>
                <div class="mt-5 grid grid-cols-2 gap-3 border-t border-hoja-claro pt-4 text-center">
                    <div><p class="text-2xl font-bold text-verde-oscuro">{{ datos.docentes }}</p><p class="text-xs text-tinta/60">Docentes</p></div>
                    <div><p class="text-2xl font-bold text-verde-oscuro">{{ datos.materias }}</p><p class="text-xs text-tinta/60">Materias</p></div>
                </div>
            {% endcall %}

            {{ lista_periodos(datos.periodos) }}
        </div>
    </div>


{# ==========================================================================
   VISTA DE SECRETARÍA / CAJA: el día a día de los cobros
   ========================================================================== #}
{% elif usuario.rol == "Secretaria_Caja" %}

    <div class="grid gap-5 md:grid-cols-3">
        {{ tarjeta_destacada("Recaudado hoy", bs(datos.recaudado_hoy),
                             datos.recibos_hoy ~ (" recibo emitido hoy" if datos.recibos_hoy == 1 else " recibos emitidos hoy"), "banknote", "verde",
                             "/recibos", "Ver recibos") }}
        {{ tarjeta_destacada("Por cobrar", bs(datos.por_cobrar),
                             datos.cargos_con_saldo ~ " cargos con saldo", "wallet", "sol",
                             "/cobros", "Registrar cobro") }}
        {{ tarjeta_destacada("Cuotas atrasadas", datos.cargos_atrasados,
                             "cargos vencidos sin pagar", "alarm-clock", "oscuro",
                             "/cobros", "Revisar") }}
    </div>

    {# Accesos rápidos #}
    <div class="mt-6 flex flex-wrap gap-3">
        <a href="/cobros" class="inline-flex items-center gap-2 rounded-xl bg-verde px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-verde-medio">
            <i data-lucide="plus" class="h-4 w-4"></i> Nuevo cobro
        </a>
        <a href="/inscripciones" class="inline-flex items-center gap-2 rounded-xl border border-verde bg-white px-4 py-2.5 text-sm font-semibold text-verde transition hover:bg-verde-claro">
            <i data-lucide="clipboard-plus" class="h-4 w-4"></i> Nueva inscripción
        </a>
        <a href="/estudiantes" class="inline-flex items-center gap-2 rounded-xl border border-verde bg-white px-4 py-2.5 text-sm font-semibold text-verde transition hover:bg-verde-claro">
            <i data-lucide="search" class="h-4 w-4"></i> Buscar estudiante
        </a>
    </div>

    <div class="mt-6 grid gap-5 lg:grid-cols-3">
        {% call panel("Últimos recibos", "receipt", "lg:col-span-2") %}
            <div class="overflow-x-auto">
                <table class="w-full text-left text-sm">
                    <thead>
                        <tr class="border-b border-hoja-claro text-xs uppercase tracking-wide text-tinta/50">
                            <th class="py-2 pr-4 font-semibold">N° recibo</th>
                            <th class="py-2 pr-4 font-semibold">Tutor</th>
                            <th class="py-2 pr-4 font-semibold">Fecha</th>
                            <th class="py-2 pr-4 font-semibold">Método</th>
                            <th class="py-2 text-right font-semibold">Total</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for r in datos.ultimos_recibos %}
                        <tr class="border-b border-hoja-claro last:border-0 hover:bg-hoja-claro/60">
                            <td class="py-3 pr-4 font-medium">{{ r.numero_recibo }}</td>
                            <td class="py-3 pr-4 text-tinta/70">{{ r.tutor }}</td>
                            <td class="py-3 pr-4 text-tinta/70">{{ r.fecha_emision.strftime('%d/%m/%Y %H:%M') }}</td>
                            <td class="py-3 pr-4"><span class="rounded-full bg-sol-claro px-2.5 py-0.5 text-xs font-semibold text-sol-oscuro">{{ r.metodo_pago }}</span></td>
                            <td class="py-3 text-right font-semibold">{{ bs(r.total_recibo) }}</td>
                        </tr>
                        {% else %}
                        <tr><td colspan="5" class="py-4 text-center text-tinta/60">Todavía no hay recibos.</td></tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        {% endcall %}

        {% call panel("Recaudación por método de pago", "chart-pie") %}
            {% set total_metodos = datos.metodos_pago | sum(attribute="total") %}
            <div class="space-y-4">
                {% for m in datos.metodos_pago %}
                {% set porcentaje = (m.total * 100 / total_metodos) | round | int if total_metodos else 0 %}
                <div>
                    <div class="mb-1 flex justify-between text-sm">
                        <span>{{ m.metodo_pago }} <span class="text-xs text-tinta/60">({{ m.cantidad }})</span></span>
                        <span class="font-semibold">{{ bs(m.total) }}</span>
                    </div>
                    <div class="h-2.5 rounded-full bg-hoja-claro">
                        <div class="h-2.5 rounded-full {{ loop.cycle('bg-verde', 'bg-sol', 'bg-verde-oscuro') }}" style="width: {{ porcentaje }}%"></div>
                    </div>
                </div>
                {% endfor %}
            </div>
        {% endcall %}
    </div>

    {% call panel("Estudiantes con saldo pendiente", "circle-alert", "mt-6") %}
        {{ tabla_deudores(datos.deudores) }}
    {% endcall %}


{# ==========================================================================
   VISTA DE DOCENTE: sus cursos y materias
   ========================================================================== #}
{% elif usuario.rol == "Docente" %}

    <div class="grid gap-5 md:grid-cols-3">
        {{ tarjeta_destacada("Mis materias", datos.asignaciones | length,
                             "asignadas en esta gestión", "book-open", "verde") }}
        {{ tarjeta_destacada("Mis estudiantes", datos.total_estudiantes,
                             "en todos mis cursos", "users", "sol") }}
        {{ tarjeta_destacada("Horas semanales", datos.horas_semanales,
                             "carga horaria total", "clock", "oscuro") }}
    </div>

    <div class="mt-6 grid gap-5 lg:grid-cols-3">
        {% call panel("Mis cursos", "graduation-cap", "lg:col-span-2") %}
            {% if datos.asignaciones %}
            <div class="grid gap-4 sm:grid-cols-2">
                {% for a in datos.asignaciones %}
                <article class="rounded-2xl border border-hoja-claro p-4 transition hover:-translate-y-0.5 hover:shadow-md">
                    <div class="flex items-start gap-3">
                        <span class="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-verde-claro text-verde">
                            <i data-lucide="book-marked" class="h-5 w-5"></i>
                        </span>
                        <div class="min-w-0">
                            <h3 class="font-semibold leading-tight">{{ a.materia }}</h3>
                            <p class="text-sm text-tinta/60">{{ a.curso }}</p>
                        </div>
                    </div>
                    <div class="mt-3 flex gap-2 text-xs">
                        <span class="rounded-full bg-sol-claro px-2.5 py-0.5 font-semibold text-sol-oscuro">{{ a.estudiantes }} estudiantes</span>
                        <span class="rounded-full bg-hoja-claro px-2.5 py-0.5 font-semibold text-tinta/70">{{ a.horas_semanales or "—" }} h/semana</span>
                    </div>
                    <div class="mt-4 flex gap-2">
                        <a href="/calificaciones" class="flex-1 rounded-lg bg-verde px-3 py-1.5 text-center text-xs font-semibold text-white transition hover:bg-verde-medio">Calificaciones</a>
                        <a href="/asistencia" class="flex-1 rounded-lg border border-verde px-3 py-1.5 text-center text-xs font-semibold text-verde transition hover:bg-verde-claro">Asistencia</a>
                    </div>
                </article>
                {% endfor %}
            </div>
            {% else %}
                <p class="rounded-2xl bg-hoja-claro p-4 text-sm">Todavía no tienes materias asignadas en esta gestión. Consulta con Dirección.</p>
            {% endif %}
        {% endcall %}

        {{ lista_periodos(datos.periodos) }}
    </div>

{% endif %}

{% endblock %}

````

---

## `05_interfaz_web/templates/login.html`

````html+jinja
<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Iniciar sesión · Colegio Fielding Bolivia</title>

    {# Tailwind + los colores del colegio (archivo compartido en static/js) #}
    <script src="https://cdn.tailwindcss.com"></script>
    <script src="{{ url_for('static', filename='js/tailwind.config.js') }}"></script>
    <script src="https://unpkg.com/lucide@latest"></script>
</head>

{# ==========================================================================
   login.html - Pantalla de ingreso.
   NO usa base.html porque aquí todavía no hay usuario ni menú.
   Recibe desde auth.py:  username (para no tener que escribirlo de nuevo)
   ========================================================================== #}
<body class="min-h-screen bg-hoja-claro font-sans text-tinta">
<div class="flex min-h-screen">

    {# ---------- Lado izquierdo: bienvenida (se oculta en celulares) ---------- #}
    <section class="relative hidden w-1/2 overflow-hidden bg-gradient-to-br from-verde via-verde-medio to-verde-oscuro p-12 text-white lg:flex lg:flex-col lg:justify-between">
        {# Círculos decorativos: los "soles" amarillos del árbol #}
        <div class="absolute -right-16 top-24 h-64 w-64 rounded-full bg-sol/20"></div>
        <div class="absolute right-40 top-10 h-24 w-24 rounded-full bg-sol/30"></div>
        <div class="absolute -bottom-20 -left-10 h-72 w-72 rounded-full bg-white/5"></div>

        <div class="relative flex items-center gap-2 text-sm font-semibold text-sol">
            <i data-lucide="sprout" class="h-5 w-5"></i> Colegio Fielding Bolivia
        </div>

        <div class="relative max-w-md">
            <h1 class="text-4xl font-bold leading-tight">Sistema de Gestión Académica, Inscripciones y Cobros</h1>
            <p class="mt-4 text-white/80">Un solo lugar para el personal del colegio: estudiantes, cobros, calificaciones y asistencia.</p>

            <ul class="mt-8 space-y-3 text-sm">
                <li class="flex items-center gap-3"><span class="rounded-lg bg-white/10 p-2"><i data-lucide="landmark" class="h-4 w-4 text-sol"></i></span> Dirección: visión general del colegio</li>
                <li class="flex items-center gap-3"><span class="rounded-lg bg-white/10 p-2"><i data-lucide="wallet" class="h-4 w-4 text-sol"></i></span> Secretaría / Caja: inscripciones y cobros</li>
                <li class="flex items-center gap-3"><span class="rounded-lg bg-white/10 p-2"><i data-lucide="book-open" class="h-4 w-4 text-sol"></i></span> Docentes: calificaciones y asistencia</li>
            </ul>
        </div>

        <p class="relative text-xs text-white/50">Acceso exclusivo para el personal autorizado.</p>
    </section>

    {# ---------- Lado derecho: formulario ---------- #}
    <main class="flex w-full items-center justify-center p-6 lg:w-1/2">
        <div class="w-full max-w-sm">

            <img src="{{ url_for('static', filename='img/logo_fielding.jpg') }}"
                 alt="Logo Colegio Fielding Bolivia"
                 class="mx-auto h-40 w-auto rounded-3xl mix-blend-multiply">

            <h2 class="mt-4 text-center text-2xl font-bold text-verde-oscuro">Iniciar sesión</h2>
            <p class="mt-1 text-center text-sm text-tinta/70">Ingresa con tu usuario del colegio</p>

            {# Mensajes enviados por auth.py con flash() #}
            {% with mensajes = get_flashed_messages(with_categories=true) %}
                {% for categoria, texto in mensajes %}
                    <div class="mt-5 flex items-center gap-2 rounded-2xl px-4 py-3 text-sm
                                {{ 'bg-red-50 text-red-700' if categoria == 'error' else 'bg-verde-claro text-verde-oscuro' }}"
                         role="alert">
                        <i data-lucide="{{ 'circle-alert' if categoria == 'error' else 'circle-check' }}" class="h-4 w-4 shrink-0"></i>
                        {{ texto }}
                    </div>
                {% endfor %}
            {% endwith %}

            {# method="post": los datos viajan "dentro" de la petición, no en la URL #}
            <form method="post" action="{{ url_for('auth.login') }}" class="mt-6 space-y-4">

                <div>
                    <label for="username" class="mb-1 block text-sm font-medium">Usuario</label>
                    <div class="relative">
                        <i data-lucide="user" class="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-tinta/40"></i>
                        <input id="username" name="username" type="text" value="{{ username }}"
                               required autofocus autocomplete="username" placeholder="ej. andrea.alcons"
                               class="w-full rounded-xl border border-hoja bg-white py-2.5 pl-10 pr-3 text-sm outline-none transition focus:border-verde focus:ring-2 focus:ring-verde/20">
                    </div>
                </div>

                <div>
                    <label for="contrasena" class="mb-1 block text-sm font-medium">Contraseña</label>
                    <div class="relative">
                        <i data-lucide="lock" class="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-tinta/40"></i>
                        <input id="contrasena" name="contrasena" type="password"
                               required autocomplete="current-password" placeholder="••••••••"
                               class="w-full rounded-xl border border-hoja bg-white py-2.5 pl-10 pr-11 text-sm outline-none transition focus:border-verde focus:ring-2 focus:ring-verde/20">
                        {# Botón para mostrar u ocultar la contraseña #}
                        <button type="button" id="ver-contrasena" aria-label="Mostrar contraseña"
                                class="absolute right-2 top-1/2 -translate-y-1/2 rounded-lg p-1.5 text-tinta/50 transition hover:bg-hoja-claro hover:text-verde">
                            <i data-lucide="eye" class="h-5 w-5"></i>
                        </button>
                    </div>
                </div>

                <button type="submit"
                        class="flex w-full items-center justify-center gap-2 rounded-xl bg-verde py-3 text-sm font-semibold text-white shadow-lg shadow-verde/30 transition hover:bg-verde-medio">
                    Ingresar <i data-lucide="arrow-right" class="h-4 w-4"></i>
                </button>
            </form>

            <p class="mt-6 text-center text-xs text-tinta/60">¿Olvidaste tu contraseña? Comunícate con Dirección.</p>
        </div>
    </main>
</div>

<script>
    lucide.createIcons();

    // Mostrar / ocultar la contraseña: cambia el campo entre "password" y "text"
    const campoContrasena = document.getElementById('contrasena');
    const botonVer = document.getElementById('ver-contrasena');
    botonVer.addEventListener('click', () => {
        const oculta = campoContrasena.type === 'password';
        campoContrasena.type = oculta ? 'text' : 'password';
        botonVer.setAttribute('aria-label', oculta ? 'Ocultar contraseña' : 'Mostrar contraseña');
        botonVer.innerHTML = `<i data-lucide="${oculta ? 'eye-off' : 'eye'}" class="h-5 w-5"></i>`;
        lucide.createIcons();
    });
</script>
</body>
</html>

````

---

## `05_interfaz_web/templates/errores/403.html`

````html+jinja
{% extends "base.html" %}
{# 403 = "Prohibido": iniciaste sesión, pero tu rol no puede ver esta página. #}

{% block titulo %}Sin permiso{% endblock %}
{% block encabezado %}Acceso restringido{% endblock %}

{% block contenido %}
<div class="mx-auto mt-6 max-w-lg rounded-3xl bg-white p-10 text-center shadow-sm">
    <span class="mx-auto flex h-20 w-20 items-center justify-center rounded-full bg-sol-claro">
        <i data-lucide="shield-alert" class="h-10 w-10 text-sol-oscuro"></i>
    </span>
    <p class="mt-6 text-sm font-semibold uppercase tracking-wider text-sol-oscuro">Error 403</p>
    <h2 class="mt-1 text-2xl font-bold text-verde-oscuro">No tienes permiso para ver esta página</h2>
    <p class="mt-3 text-sm text-tinta/70">
        Esta sección no está disponible para tu rol.
        Si crees que es un error, comunícate con Dirección.
    </p>
    <a href="{{ url_for('inicio') }}"
       class="mt-6 inline-flex items-center gap-2 rounded-xl bg-verde px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-verde-medio">
        <i data-lucide="house" class="h-4 w-4"></i> Volver al inicio
    </a>
</div>
{% endblock %}

````

---

## `05_interfaz_web/templates/errores/404.html`

````html+jinja
{% extends "base.html" %}
{# 404 = "No encontrado": la dirección no existe (o todavía no la construimos). #}

{% block titulo %}Página no encontrada{% endblock %}
{% block encabezado %}Página no encontrada{% endblock %}

{% block contenido %}
<div class="mx-auto mt-6 max-w-lg rounded-3xl bg-white p-10 text-center shadow-sm">
    <span class="mx-auto flex h-20 w-20 items-center justify-center rounded-full bg-verde-claro">
        <i data-lucide="construction" class="h-10 w-10 text-verde"></i>
    </span>
    <p class="mt-6 text-sm font-semibold uppercase tracking-wider text-verde">Error 404</p>
    <h2 class="mt-1 text-2xl font-bold text-verde-oscuro">Esta página no existe… todavía</h2>
    <p class="mt-3 text-sm text-tinta/70">
        Puede que la dirección esté mal escrita, o que este módulo
        aún esté en construcción.
    </p>
    <a href="{{ url_for('inicio') }}"
       class="mt-6 inline-flex items-center gap-2 rounded-xl bg-verde px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-verde-medio">
        <i data-lucide="house" class="h-4 w-4"></i> Volver al inicio
    </a>
</div>
{% endblock %}

````

---

## `(carpeta hermana) 04_sql_postgresql/01_ddl.sql`

````sql
-- ============================================================================
-- PROYECTO: Base de Datos - Colegio Fielding Bolivia
-- ARCHIVO:  01_ddl.sql (Creación de las 19 tablas en PostgreSQL - 3FN)
-- ============================================================================



-- ============================================================================
-- BLOQUE G1: ESTRUCTURA ACADÉMICA Y TARIFAS
-- ============================================================================

CREATE TABLE usuario (
    id_usuario INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre_completo VARCHAR(120) NOT NULL,
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    rol VARCHAR(20) NOT NULL CHECK (rol IN ('Secretaria_Caja', 'Direccion', 'Docente'))
);

CREATE TABLE gestion (
    id_gestion INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    anio INTEGER NOT NULL UNIQUE CHECK (anio >= 2024),
    dia_vencimiento INTEGER NOT NULL DEFAULT 10 CHECK (dia_vencimiento BETWEEN 1 AND 28),
    estado VARCHAR(15) NOT NULL DEFAULT 'Activa' CHECK (estado IN ('Activa', 'Cerrada'))
);

CREATE TABLE nivel (
    id_nivel INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre VARCHAR(30) NOT NULL UNIQUE CHECK (nombre IN ('Inicial', 'Primaria', 'Secundaria'))
);

CREATE TABLE grado (
    id_grado INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_nivel INTEGER NOT NULL REFERENCES nivel(id_nivel),
    nombre VARCHAR(40) NOT NULL,
    numero_orden INTEGER NOT NULL CHECK (numero_orden BETWEEN 1 AND 6),
    UNIQUE (id_nivel, nombre)
);

CREATE TABLE paralelo (
    id_paralelo INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_grado INTEGER NOT NULL REFERENCES grado(id_grado),
    id_gestion INTEGER NOT NULL REFERENCES gestion(id_gestion),
    letra VARCHAR(5) NOT NULL DEFAULT 'U',
    cupo_maximo INTEGER NOT NULL DEFAULT 40 CHECK (cupo_maximo > 0),
    UNIQUE (id_grado, id_gestion, letra)
);

CREATE TABLE tarifa_nivel (
    id_tarifa INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_nivel INTEGER NOT NULL REFERENCES nivel(id_nivel),
    id_gestion INTEGER NOT NULL REFERENCES gestion(id_gestion),
    costo_matricula NUMERIC(10,2) NOT NULL CHECK (costo_matricula >= 0),
    costo_mensualidad NUMERIC(10,2) NOT NULL CHECK (costo_mensualidad > 0),
    UNIQUE (id_nivel, id_gestion)
);

-- ============================================================================
-- BLOQUE G2: PERSONAS E INSCRIPCIÓN
-- ============================================================================

CREATE TABLE tutor (
    id_tutor INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre_completo VARCHAR(120) NOT NULL,
    parentesco VARCHAR(30) DEFAULT 'Tutor',
    ci VARCHAR(25) UNIQUE,
    telefono VARCHAR(50)
);

CREATE TABLE estudiante (
    id_estudiante INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_tutor INTEGER NOT NULL REFERENCES tutor(id_tutor),
    nombre_completo VARCHAR(120) NOT NULL,
    genero CHAR(1) CHECK (genero IN ('M', 'F')),
    fecha_nacimiento DATE,
    lugar_nacimiento VARCHAR(60),
    direccion_actual VARCHAR(200),
    ci VARCHAR(25) UNIQUE,
    rude VARCHAR(30) UNIQUE
);

CREATE TABLE inscripcion (
    id_inscripcion INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_estudiante INTEGER NOT NULL REFERENCES estudiante(id_estudiante),
    id_paralelo INTEGER NOT NULL REFERENCES paralelo(id_paralelo),
    id_gestion INTEGER NOT NULL REFERENCES gestion(id_gestion),
    fecha_inscripcion DATE NOT NULL DEFAULT CURRENT_DATE,
    mes_inicio INTEGER NOT NULL DEFAULT 2 CHECK (mes_inicio BETWEEN 2 AND 11),
    orden_hermano INTEGER NOT NULL DEFAULT 1 CHECK (orden_hermano >= 1),
    porcentaje_descuento NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (porcentaje_descuento BETWEEN 0 AND 100),
    estado VARCHAR(20) NOT NULL DEFAULT 'Activo' CHECK (estado IN ('Activo', 'Retirado', 'Concluido', 'Oyente')),
    fecha_retiro DATE,
    UNIQUE (id_estudiante, id_gestion),
    CHECK (fecha_retiro IS NULL OR fecha_retiro >= fecha_inscripcion)
);

-- ============================================================================
-- BLOQUE G3: COBROS Y CAJA
-- ============================================================================

CREATE TABLE concepto_cobro (
    id_concepto INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre VARCHAR(60) NOT NULL UNIQUE,
    tipo_concepto VARCHAR(20) NOT NULL CHECK (tipo_concepto IN ('Matricula', 'Mensualidad', 'Extra')),
    monto_referencial NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (monto_referencial >= 0)
);

CREATE TABLE cargo_estudiante (
    id_cargo INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_inscripcion INTEGER NOT NULL REFERENCES inscripcion(id_inscripcion),
    id_concepto INTEGER NOT NULL REFERENCES concepto_cobro(id_concepto),
    mes_numero INTEGER CHECK (mes_numero IS NULL OR mes_numero BETWEEN 2 AND 11),
    fecha_vencimiento DATE NOT NULL,
    monto_base NUMERIC(10,2) NOT NULL CHECK (monto_base >= 0),
    descuento_hermano NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (descuento_hermano >= 0),
    descuento_anticipado NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (descuento_anticipado >= 0),
    monto_final NUMERIC(10,2) NOT NULL CHECK (monto_final >= 0),
    saldo_pendiente NUMERIC(10,2) NOT NULL CHECK (saldo_pendiente >= 0),
    estado VARCHAR(20) NOT NULL DEFAULT 'Pendiente'
        CHECK (estado IN ('Pendiente', 'Parcial', 'Pagado', 'Atrasado', 'No_Exigible')),
    CHECK (saldo_pendiente <= monto_final)
);

CREATE TABLE recibo (
    id_recibo INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    numero_recibo VARCHAR(25) NOT NULL UNIQUE,
    id_tutor INTEGER NOT NULL REFERENCES tutor(id_tutor),
    id_usuario INTEGER NOT NULL REFERENCES usuario(id_usuario),
    fecha_emision TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    metodo_pago VARCHAR(20) NOT NULL CHECK (metodo_pago IN ('Efectivo', 'QR', 'Transferencia')),
    total_recibo NUMERIC(10,2) NOT NULL CHECK (total_recibo > 0),
    observacion VARCHAR(200)
);

CREATE TABLE detalle_recibo (
    id_detalle INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_recibo INTEGER NOT NULL REFERENCES recibo(id_recibo),
    id_cargo INTEGER NOT NULL REFERENCES cargo_estudiante(id_cargo),
    monto_abonado NUMERIC(10,2) NOT NULL CHECK (monto_abonado > 0)
);

-- ============================================================================
-- BLOQUE G4: NOTAS Y ASISTENCIAS
-- ============================================================================

CREATE TABLE periodo (
    id_periodo INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_gestion INTEGER NOT NULL REFERENCES gestion(id_gestion),
    nombre VARCHAR(40) NOT NULL,
    numero_periodo INTEGER NOT NULL CHECK (numero_periodo BETWEEN 1 AND 3),
    fecha_inicio DATE NOT NULL,
    fecha_fin DATE NOT NULL,
    estado VARCHAR(15) NOT NULL DEFAULT 'Abierto' CHECK (estado IN ('Abierto', 'Cerrado')),
    UNIQUE (id_gestion, numero_periodo),
    CHECK (fecha_fin >= fecha_inicio)
);

CREATE TABLE docente (
    id_docente INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_usuario INTEGER UNIQUE REFERENCES usuario(id_usuario),
    nombre_completo VARCHAR(120) NOT NULL,
    ci VARCHAR(25) UNIQUE,
    telefono VARCHAR(30),
    especialidad VARCHAR(80)
);

CREATE TABLE materia (
    id_materia INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre VARCHAR(80) NOT NULL UNIQUE,
    sigla VARCHAR(15) NOT NULL UNIQUE
);

CREATE TABLE asignacion_materia (
    id_asignacion INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_paralelo INTEGER NOT NULL REFERENCES paralelo(id_paralelo),
    id_materia INTEGER NOT NULL REFERENCES materia(id_materia),
    id_docente INTEGER NOT NULL REFERENCES docente(id_docente),
    horas_semanales INTEGER CHECK (horas_semanales IS NULL OR horas_semanales > 0),
    UNIQUE (id_paralelo, id_materia)
);

CREATE TABLE calificacion (
    id_calificacion INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_inscripcion INTEGER NOT NULL REFERENCES inscripcion(id_inscripcion),
    id_asignacion INTEGER NOT NULL REFERENCES asignacion_materia(id_asignacion),
    id_periodo INTEGER NOT NULL REFERENCES periodo(id_periodo),
    nota_ser NUMERIC(5,2) CHECK (nota_ser IS NULL OR nota_ser BETWEEN 0 AND 10),
    nota_saber NUMERIC(5,2) CHECK (nota_saber IS NULL OR nota_saber BETWEEN 0 AND 45),
    nota_hacer NUMERIC(5,2) CHECK (nota_hacer IS NULL OR nota_hacer BETWEEN 0 AND 40),
    nota_decidir NUMERIC(5,2) CHECK (nota_decidir IS NULL OR nota_decidir BETWEEN 0 AND 10),
    nota_autoevaluacion NUMERIC(5,2) CHECK (nota_autoevaluacion IS NULL OR nota_autoevaluacion BETWEEN 0 AND 5),
    nota_trimestral NUMERIC(5,2) CHECK (nota_trimestral IS NULL OR nota_trimestral BETWEEN 0 AND 100),
    valoracion_literal VARCHAR(40),
    tuvo_recuperacion BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (id_inscripcion, id_asignacion, id_periodo),
    CHECK (nota_trimestral IS NOT NULL OR valoracion_literal IS NOT NULL)
);

CREATE TABLE asistencia (
    id_asistencia INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_inscripcion INTEGER NOT NULL REFERENCES inscripcion(id_inscripcion),
    id_asignacion INTEGER NOT NULL REFERENCES asignacion_materia(id_asignacion),
    fecha DATE NOT NULL,
    estado VARCHAR(15) NOT NULL CHECK (estado IN ('Presente', 'Falta', 'Atraso', 'Licencia')),
    observacion VARCHAR(150),
    UNIQUE (id_inscripcion, id_asignacion, fecha)
);
````

---

## `(carpeta hermana) 04_sql_postgresql/06_operaciones_vistas.sql`

````sql
-- ============================================================================
-- PROYECTO: Base de Datos - Colegio Fielding Bolivia
-- ARCHIVO:  06_operaciones_vistas.sql (3 Operaciones Transaccionales y 3 Vistas)
-- ============================================================================

-- ============================================================================
-- PARTE A: 3 OPERACIONES COMPLETAS DEL NEGOCIO (TRANSACCIONES)
-- ============================================================================

-- OPERACIÓN 1: Cobro en caja de mensualidad pendiente (Laila Astete - Noviembre, id_cargo = 3)
BEGIN;
    INSERT INTO recibo (numero_recibo, id_tutor, id_usuario, fecha_emision, metodo_pago, total_recibo, observacion)
    VALUES ('REC-2026-0005', 16, 1, CURRENT_TIMESTAMP, 'QR', 758.40, 'Cancelación mensualidad noviembre Laila Astete');

    INSERT INTO detalle_recibo (id_recibo, id_cargo, monto_abonado)
    VALUES (currval(pg_get_serial_sequence('recibo', 'id_recibo')), 3, 758.40);

    UPDATE cargo_estudiante
    SET saldo_pendiente = 0.00,
        estado = 'Pagado'
    WHERE id_cargo = 3;
COMMIT;

-- OPERACIÓN 2: Carga de nota del 3er Trimestre y cierre oficial del periodo por Dirección (RN10)
BEGIN;
    INSERT INTO calificacion (id_inscripcion, id_asignacion, id_periodo, nota_ser, nota_saber, nota_hacer, nota_decidir, nota_autoevaluacion, nota_trimestral, tuvo_recuperacion)
    VALUES (15, 1, 3, 5.00, 41.00, 38.00, 5.00, 5.00, 94.00, FALSE);

    UPDATE periodo
    SET estado = 'Cerrado'
    WHERE id_periodo = 3;
COMMIT;

-- OPERACIÓN 3: Registro de asistencia diaria de una clase y verificación inmediata
BEGIN;
    INSERT INTO asistencia (id_inscripcion, id_asignacion, fecha, estado, observacion) VALUES
    (15, 1, '2026-03-11', 'Presente', NULL),
    (16, 1, '2026-03-11', 'Presente', NULL);
COMMIT;

-- ============================================================================
-- PARTE B: 3 VISTAS (VIEWS) PARA REPORTES DE DIRECCIÓN Y SECRETARÍA
-- ============================================================================

-- VISTA 1: Estado de cuenta financiero por estudiante
CREATE OR REPLACE VIEW vw_estado_cuenta_estudiantes AS
SELECT
    i.id_inscripcion,
    e.nombre_completo AS estudiante,
    n.nombre AS nivel,
    g.nombre AS curso,
    t.nombre_completo AS tutor,
    COALESCE(t.telefono, 'S/N') AS telefono_tutor,
    i.estado AS estado_inscripcion,
    COALESCE(SUM(c.monto_final) FILTER (WHERE c.estado <> 'No_Exigible'), 0.00) AS total_exigible_bs,
    COALESCE(SUM(c.monto_final - c.saldo_pendiente) FILTER (WHERE c.estado <> 'No_Exigible'), 0.00) AS total_pagado_bs,
    COALESCE(SUM(c.saldo_pendiente) FILTER (WHERE c.estado <> 'No_Exigible'), 0.00) AS saldo_pendiente_bs
FROM inscripcion i
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN tutor t ON e.id_tutor = t.id_tutor
JOIN paralelo p ON i.id_paralelo = p.id_paralelo
JOIN grado g ON p.id_grado = g.id_grado
JOIN nivel n ON g.id_nivel = n.id_nivel
LEFT JOIN cargo_estudiante c ON i.id_inscripcion = c.id_inscripcion
GROUP BY i.id_inscripcion, e.nombre_completo, n.nombre, g.nombre, t.nombre_completo, t.telefono, i.estado;

-- VISTA 2: Boletín académico trimestral consolidado
CREATE OR REPLACE VIEW vw_boletin_trimestral AS
SELECT
    per.nombre AS trimestre,
    per.estado AS estado_periodo,
    n.nombre AS nivel,
    g.nombre AS curso,
    e.nombre_completo AS estudiante,
    m.nombre AS materia,
    d.nombre_completo AS docente,
    cal.nota_ser,
    cal.nota_saber,
    cal.nota_hacer,
    cal.nota_decidir,
    cal.nota_autoevaluacion,
    cal.nota_trimestral,
    cal.valoracion_literal,
    CASE
        WHEN cal.valoracion_literal IS NOT NULL THEN cal.valoracion_literal
        WHEN cal.nota_trimestral >= 51 THEN 'APROBADO'
        ELSE 'REPROBADO'
    END AS resultado
FROM calificacion cal
JOIN inscripcion i ON cal.id_inscripcion = i.id_inscripcion
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN periodo per ON cal.id_periodo = per.id_periodo
JOIN asignacion_materia am ON cal.id_asignacion = am.id_asignacion
JOIN paralelo p ON am.id_paralelo = p.id_paralelo
JOIN grado g ON p.id_grado = g.id_grado
JOIN nivel n ON g.id_nivel = n.id_nivel
JOIN materia m ON am.id_materia = m.id_materia
JOIN docente d ON am.id_docente = d.id_docente;

-- VISTA 3: Resumen de asistencia y faltas equivalentes por atrasos (3 atrasos = 1 falta)
CREATE OR REPLACE VIEW vw_resumen_asistencia_materia AS
SELECT
    g.nombre AS curso,
    e.nombre_completo AS estudiante,
    m.nombre AS materia,
    COUNT(*) FILTER (WHERE a.estado = 'Presente') AS presentes,
    COUNT(*) FILTER (WHERE a.estado = 'Licencia') AS licencias,
    COUNT(*) FILTER (WHERE a.estado = 'Falta') AS faltas,
    COUNT(*) FILTER (WHERE a.estado = 'Atraso') AS atrasos,
    (COUNT(*) FILTER (WHERE a.estado = 'Falta') + (COUNT(*) FILTER (WHERE a.estado = 'Atraso') / 3)) AS faltas_totales_computadas
FROM asistencia a
JOIN inscripcion i ON a.id_inscripcion = i.id_inscripcion
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN asignacion_materia am ON a.id_asignacion = am.id_asignacion
JOIN paralelo p ON am.id_paralelo = p.id_paralelo
JOIN grado g ON p.id_grado = g.id_grado
JOIN materia m ON am.id_materia = m.id_materia
GROUP BY g.nombre, e.nombre_completo, m.nombre;

-- Prueba rápida de las 3 vistas:
SELECT * FROM vw_estado_cuenta_estudiantes ORDER BY saldo_pendiente_bs DESC;
SELECT * FROM vw_boletin_trimestral;
SELECT * FROM vw_resumen_asistencia_materia;
````

