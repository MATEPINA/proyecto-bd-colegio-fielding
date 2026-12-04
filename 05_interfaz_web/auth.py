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

import limite_intentos
from db import consultar_uno

# Un Blueprint es como un "módulo" de rutas que luego se registra en app.py.
bp = Blueprint("auth", __name__)

# Hash de relleno: se usa cuando el username no existe, para que la respuesta
# tarde lo mismo que con un usuario real (así no se puede adivinar qué
# usernames existen midiendo el tiempo).
_HASH_DE_RELLENO = generate_password_hash("contraseña-de-relleno")

# ---------------------------------------------------------------------------
# ¿Ya existe la columna usuario.activo?  (Paso 11, 04_sql_postgresql/07_usuario_activo.sql)
# Mientras no se ejecute ese SQL, todas las cuentas cuentan como activas y el
# sitio funciona igual que antes. Cuando la columna aparece, se recuerda.
# ---------------------------------------------------------------------------
_hay_columna_activo = False


def hay_columna_activo():
    global _hay_columna_activo
    if not _hay_columna_activo:
        _hay_columna_activo = consultar_uno(
            """SELECT 1 AS si FROM information_schema.columns
               WHERE table_schema = current_schema() AND table_name = 'usuario' AND column_name = 'activo'"""
        ) is not None
    return _hay_columna_activo


def sql_activo():
    """El texto SQL para leer si la cuenta está activa (u = alias de la tabla usuario)."""
    return "u.activo" if hay_columna_activo() else "TRUE"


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
        f"""
        SELECT u.id_usuario, u.username, u.nombre_completo AS nombre, u.rol, {sql_activo()} AS activo
        FROM usuario u
        WHERE u.id_usuario = %s
        """,
        (id_usuario,),
    )
    if g.usuario is None:
        # El usuario fue borrado de la base: cerramos su sesión.
        session.clear()
    elif not g.usuario["activo"]:
        # Dirección desactivó la cuenta: sale del sistema en su próxima visita.
        g.usuario = None
        session.clear()
        flash("Tu cuenta fue desactivada. Consulta con Dirección.", "error")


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
        username = request.form.get("username", "").strip()[:50]
        contrasena = request.form.get("contrasena", "")
        ip = request.remote_addr or "?"

        # ¿Este equipo / esta cuenta está frenada por demasiados intentos?
        espera = limite_intentos.segundos_de_espera(ip, username)
        if espera:
            minutos = (espera + 59) // 60
            flash(f"Demasiados intentos fallidos. Espera {minutos} minuto(s) y vuelve a probar.", "error")
            return render_template("login.html", username=username), 429

        usuario = consultar_uno(
            f"SELECT u.id_usuario, u.password_hash, {sql_activo()} AS activo FROM usuario u WHERE u.username = %s",
            (username,),
        )
        hash_guardado = usuario["password_hash"] if usuario else _HASH_DE_RELLENO
        contrasena_correcta = check_password_hash(hash_guardado, contrasena)

        if usuario and contrasena_correcta and not usuario["activo"]:
            # Solo lo decimos a quien sabe la contraseña (no revela nada a un intruso).
            flash("Tu cuenta está desactivada. Consulta con Dirección.", "error")
            return render_template("login.html", username=username), 403

        if usuario and contrasena_correcta:
            limite_intentos.registrar_exito(ip, username)
            session.clear()  # empezamos una sesión limpia
            session["id_usuario"] = usuario["id_usuario"]
            return redirect(url_for("inicio"))

        limite_intentos.registrar_fallo(ip, username)
        # Mensaje genérico: no decimos si falló el usuario o la contraseña.
        flash("Usuario o contraseña incorrectos.", "error")
        return render_template("login.html", username=username), 401

    return render_template("login.html", username=username)


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Cerraste sesión correctamente.", "exito")
    return redirect(url_for("auth.login"))
