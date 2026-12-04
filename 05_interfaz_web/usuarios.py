"""
usuarios.py - Paso 11B: CUENTAS DEL SISTEMA (solo Dirección)
=============================================================
Muestra todas las cuentas y permite ACTIVARLAS o DESACTIVARLAS.

Decisiones del colegio:
  - Las cuentas NO se crean desde el sitio: se crean con crear_cuentas_docentes.py
    (docentes) o directamente en la base (personal).
  - Las contraseñas tampoco se cambian aquí (asignar_contrasena.py).
  - Nada se borra: una cuenta desactivada simplemente no puede entrar.

Protecciones:
  - Nadie puede desactivar su PROPIA cuenta (así nunca queda el colegio sin Dirección).
  - Si falta la columna "activo" (no se ejecutó 07_usuario_activo.sql), la página
    solo muestra la lista y avisa.
"""

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from academico import sin_tildes
from auth import hay_columna_activo, rol_requerido, sql_activo
from db import consultar_todos, obtener_conexion
from estudiantes import _escapar_like

bp = Blueprint("usuarios", __name__, url_prefix="/usuarios")
ROLES = {"Direccion": "Dirección", "Secretaria_Caja": "Secretaría / Caja", "Docente": "Docente"}


def lista_usuarios(q, rol, estado):
    condiciones, parametros = [], []
    if q:
        patron = f"%{_escapar_like(q.lower())}%"
        condiciones.append(f"({sin_tildes('u.nombre_completo')} LIKE {sin_tildes('%s')} OR u.username LIKE %s)")
        parametros += [patron, patron]
    if rol in ROLES:
        condiciones.append("u.rol = %s"); parametros.append(rol)
    if estado in ("activas", "desactivadas"):
        condiciones.append(f"{sql_activo()} = %s"); parametros.append(estado == "activas")
    where = ("WHERE " + " AND ".join(condiciones)) if condiciones else ""
    return consultar_todos(
        f"""SELECT u.id_usuario, u.nombre_completo, u.username, u.rol, {sql_activo()} AS activo,
                   d.id_docente,
                   left(u.password_hash, 7) IN ('scrypt:', 'pbkdf2:') AS tiene_clave   -- hash real de werkzeug
            FROM usuario u
            LEFT JOIN docente d ON d.id_usuario = u.id_usuario
            {where}
            ORDER BY activo DESC, CASE u.rol WHEN 'Direccion' THEN 1 WHEN 'Secretaria_Caja' THEN 2 ELSE 3 END,
                     u.nombre_completo""",
        parametros,
    )


def docentes_sin_cuenta():
    return consultar_todos(
        "SELECT id_docente, nombre_completo FROM docente WHERE id_usuario IS NULL ORDER BY nombre_completo"
    )


def cambiar_estado(id_usuario, activar):
    """
    UPDATE condicional: solo cambia si el estado actual es el contrario.
    Devuelve el username, o None si no había nada que cambiar.
    Si se desactiva una cuenta de Dirección, bloquea (FOR UPDATE) las cuentas de
    Dirección activas para que dos directores no se desactiven a la vez.
    """
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            if not activar:
                cursor.execute("SELECT id_usuario FROM usuario WHERE rol = 'Direccion' AND activo FOR UPDATE")
                direcciones = {fila["id_usuario"] for fila in cursor.fetchall()}
                if direcciones == {id_usuario}:
                    raise ValueError("No se puede desactivar la última cuenta de Dirección.")
            cursor.execute(
                "UPDATE usuario SET activo = %s WHERE id_usuario = %s AND activo = %s RETURNING username",
                (activar, id_usuario, not activar),
            )
            fila = cursor.fetchone()
    return fila["username"] if fila else None


@bp.route("/")
@rol_requerido("Direccion")
def usuarios():
    q = " ".join(request.args.get("q", "").split())[:60]
    rol = request.args.get("rol", "")
    estado = request.args.get("estado", "")
    return render_template(
        "usuarios/lista.html",
        usuarios=lista_usuarios(q, rol, estado), sin_cuenta=docentes_sin_cuenta(),
        q=q, rol=rol, estado=estado, roles=ROLES, columna=hay_columna_activo(),
    )


@bp.route("/<int:id_usuario>/estado", methods=["POST"])
@rol_requerido("Direccion")
def estado_usuario(id_usuario):
    accion = request.form.get("accion")
    if accion not in ("activar", "desactivar"):
        abort(400)
    destino = request.form.get("volver", "")   # para volver con los mismos filtros
    # Solo se acepta volver a /usuarios... (nunca a otro sitio: evita "redirecciones abiertas")
    volver = redirect(destino if destino.startswith("/usuarios") else url_for("usuarios.usuarios"))
    if not hay_columna_activo():
        flash("Primero hay que ejecutar 07_usuario_activo.sql en la base de datos.", "error")
        return volver
    if accion == "desactivar" and id_usuario == g.usuario["id_usuario"]:
        flash("No puedes desactivar tu propia cuenta.", "error")
        return volver
    try:
        username = cambiar_estado(id_usuario, accion == "activar")
    except ValueError as error:
        flash(str(error), "error")
        return volver
    if username is None:
        flash("No se cambió nada (la cuenta no existe o ya estaba así).", "error")
    elif accion == "activar":
        flash(f"Cuenta «{username}» activada: ya puede iniciar sesión.", "exito")
    else:
        flash(f"Cuenta «{username}» desactivada: ya no puede entrar al sistema.", "exito")
    return volver
