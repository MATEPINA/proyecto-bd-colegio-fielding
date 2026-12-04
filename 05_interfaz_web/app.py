"""
app.py - Punto de inicio del sitio web (Colegio Fielding Bolivia)

Aquí se crea la aplicación Flask, se "enchufan" los módulos (Blueprints)
y se definen las RUTAS principales.
"""

import os

from flask import Flask, g, jsonify, render_template
from werkzeug.middleware.proxy_fix import ProxyFix

# Al importar db.py también se carga el archivo .env (load_dotenv está allí).
from db import consultar_todos, consultar_uno
from auth import bp as auth_bp, login_requerido
from estudiantes import bp as estudiantes_bp
from inscripciones import bp as inscripciones_bp
from cobros import bp as cobros_bp
from academico import bp as academico_bp
from notas import bp as notas_bp
from reportes import bp as reportes_bp
from usuarios import bp as usuarios_bp
import seguridad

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

# En la nube (Render) se pone la variable EN_LA_NUBE=1. Entonces:
#  - ProxyFix: Render recibe las visitas y nos las pasa; así Flask conoce la IP
#    REAL del visitante (la usa el límite de intentos de login) y sabe que es HTTPS.
#    Solo se activa en la nube: en tu PC alguien podría falsificar esa cabecera.
#  - SESSION_COOKIE_SECURE: la cookie de sesión solo viaja por HTTPS (cifrada).
if os.getenv("EN_LA_NUBE") == "1":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
    app.config["SESSION_COOKIE_SECURE"] = True


@app.after_request
def cabeceras_de_seguridad(respuesta):
    """Instrucciones extra al navegador en CADA respuesta."""
    respuesta.headers.setdefault("X-Frame-Options", "DENY")             # nadie nos mete en un <iframe>
    respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")   # no "adivinar" tipos de archivo
    respuesta.headers.setdefault("Referrer-Policy", "same-origin")      # no filtrar URLs a otros sitios
    return respuesta

# Protección CSRF: todo formulario POST debe traer el token secreto (ver seguridad.py).
seguridad.iniciar(app)


# Filtros de Jinja para mostrar fechas al estilo boliviano en CUALQUIER plantilla:
#   {{ recibo.fecha_emision | fecha_hora }}  →  "08/03/2026 11:30"
#   {{ cuota.fecha_vencimiento | fecha }}    →  "10/03/2026"
@app.template_filter("fecha")
def filtro_fecha(valor):
    return valor.strftime("%d/%m/%Y") if valor else "—"


@app.template_filter("fecha_hora")
def filtro_fecha_hora(valor):
    return valor.strftime("%d/%m/%Y %H:%M") if valor else "—"

# "Enchufamos" los módulos (Blueprints):
app.register_blueprint(auth_bp)         # rutas /login y /logout
app.register_blueprint(estudiantes_bp)  # rutas /estudiantes/...
app.register_blueprint(inscripciones_bp)  # rutas /inscripciones/...
app.register_blueprint(cobros_bp)       # rutas /cobros/ y /recibos/...
app.register_blueprint(academico_bp)    # rutas /docentes/... y /materias/...
app.register_blueprint(notas_bp)        # rutas /calificaciones/...
app.register_blueprint(reportes_bp)       # rutas /reportes/...
app.register_blueprint(usuarios_bp)       # rutas /usuarios/...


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
