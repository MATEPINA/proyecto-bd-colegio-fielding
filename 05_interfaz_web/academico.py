"""
academico.py - Módulo Académico: DOCENTES y MATERIAS (Blueprint)

Paso 8A: DOCENTES → lista, ficha (sus materias y cursos), registrar y editar.
         MATERIAS → lista, registrar y editar (nombre y sigla únicos).
Paso 8B: ASIGNACIONES → qué docente dicta qué materia en cada curso (asignar y
         cambiar docente u horas; sin eliminar).

Reglas acordadas contigo:
  - Desde el sitio NUNCA se elimina nada: solo se registra y se edita.
  - Las cuentas de usuario de los docentes se crean en el Paso 11 (Usuarios).

Quién puede entrar: solo Dirección.
"""

import re

import psycopg
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from auth import rol_requerido
from db import consultar_todos, consultar_uno, obtener_conexion
from estudiantes import GESTION_ACTIVA, _escapar_like, _existe, _texto

# Sin url_prefix: atiende dos direcciones del menú, /docentes y /materias
bp = Blueprint("academico", __name__)


def sin_tildes(expresion):
    """
    Devuelve SQL que pasa un texto a minúsculas y le quita las tildes:
    'Robótica' → 'robotica'. translate() cambia cada letra de la 1.ª lista por
    la de la misma posición en la 2.ª. (Solo arma texto SQL fijo; los valores
    del usuario siguen yendo como parámetros %s.)
    """
    return f"translate(lower({expresion}), 'áéíóúüñ', 'aeiouun')"


# ---------------------------------------------------------------------------
# DOCENTES - lectura
# ---------------------------------------------------------------------------
def buscar_docentes(q):
    """Todos los docentes (son pocos: no hace falta paginar), con su cuenta y sus materias."""
    condicion, parametros = "", []
    if q:
        patron = f"%{_escapar_like(q)}%"
        # sin_tildes(): "robot" encuentra "Robótica" y "maria" encuentra "María"
        condicion = f"""WHERE {sin_tildes('d.nombre_completo')} LIKE {sin_tildes('%s')}
                           OR {sin_tildes('d.especialidad')} LIKE {sin_tildes('%s')}
                           OR d.ci ILIKE %s"""
        parametros = [patron, patron, patron]
    return consultar_todos(
        f"""
        SELECT d.id_docente, d.nombre_completo, d.ci, d.telefono, d.especialidad,
               u.username,
               (SELECT string_agg(m.sigla || ' · ' || g.nombre || ' ' || p.letra, ', '
                                  ORDER BY g.id_grado, m.sigla)
                  FROM asignacion_materia am
                  JOIN materia m  ON m.id_materia = am.id_materia
                  JOIN paralelo p ON p.id_paralelo = am.id_paralelo
                  JOIN grado g    ON g.id_grado = p.id_grado
                 WHERE am.id_docente = d.id_docente
                   AND p.id_gestion = {GESTION_ACTIVA}) AS materias,
               (SELECT COALESCE(SUM(am.horas_semanales), 0)
                  FROM asignacion_materia am
                  JOIN paralelo p ON p.id_paralelo = am.id_paralelo
                 WHERE am.id_docente = d.id_docente
                   AND p.id_gestion = {GESTION_ACTIVA}) AS horas
        FROM docente d
        LEFT JOIN usuario u ON u.id_usuario = d.id_usuario
        {condicion}
        ORDER BY d.nombre_completo
        """,
        parametros,
    )


def datos_docente(id_docente):
    docente = consultar_uno(
        """
        SELECT d.id_docente, d.nombre_completo, d.ci, d.telefono, d.especialidad,
               u.username
        FROM docente d
        LEFT JOIN usuario u ON u.id_usuario = d.id_usuario
        WHERE d.id_docente = %s
        """,
        (id_docente,),
    )
    if docente is None:
        return None
    # Sus asignaciones (de todas las gestiones, la más reciente primero)
    asignaciones = consultar_todos(
        """
        SELECT ge.anio AS gestion, m.nombre AS materia, m.sigla,
               n.nombre AS nivel, g.nombre || ' ' || p.letra AS curso,
               am.horas_semanales,
               (SELECT COUNT(*) FROM inscripcion i
                 WHERE i.id_paralelo = am.id_paralelo AND i.estado IN ('Activo', 'Oyente')) AS estudiantes,
               (SELECT COUNT(*) FROM calificacion c WHERE c.id_asignacion = am.id_asignacion) AS notas,
               (SELECT COUNT(*) FROM asistencia a WHERE a.id_asignacion = am.id_asignacion) AS asistencias
        FROM asignacion_materia am
        JOIN materia m  ON m.id_materia = am.id_materia
        JOIN paralelo p ON p.id_paralelo = am.id_paralelo
        JOIN gestion ge ON ge.id_gestion = p.id_gestion
        JOIN grado g    ON g.id_grado = p.id_grado
        JOIN nivel n    ON n.id_nivel = g.id_nivel
        WHERE am.id_docente = %s
        ORDER BY ge.anio DESC, n.id_nivel, g.numero_orden, m.nombre
        """,
        (id_docente,),
    )
    return {"docente": docente, "asignaciones": asignaciones}


# ---------------------------------------------------------------------------
# DOCENTES - registrar y editar (ESTO SÍ ESCRIBE EN LA BD)
# ---------------------------------------------------------------------------
def validar_docente(formulario, id_docente=None):
    """Revisa el formulario ANTES de tocar la base. Devuelve (datos_limpios, errores)."""
    errores = {}
    d = {
        # El nombre se guarda tal como se escribe (tus datos usan "Rocio Jhessica ..."),
        # solo se quitan los espacios de más.
        "nombre_completo": _texto(formulario, "nombre_completo", 120),
        "ci": _texto(formulario, "ci", 25, mayusculas=True),
        "telefono": _texto(formulario, "telefono", 30),
        "especialidad": _texto(formulario, "especialidad", 80),
    }
    if not d["nombre_completo"]:
        errores["nombre_completo"] = "El nombre completo es obligatorio."
    elif len(d["nombre_completo"].split()) < 2:
        errores["nombre_completo"] = "Escribe al menos un nombre y un apellido."

    yo = id_docente or -1   # al registrar no hay "yo": -1 nunca coincide
    if d["ci"] and _existe("SELECT 1 FROM docente WHERE ci = %s AND id_docente <> %s", (d["ci"], yo)):
        errores["ci"] = "Ya existe otro docente con este CI."
    if d["telefono"] and not re.fullmatch(r"[0-9 +\-/]+", d["telefono"]):
        errores["telefono"] = "El teléfono solo puede tener números, espacios, + o -."
    return d, errores


def guardar_docente(d, id_docente=None):
    """INSERT (registrar) o UPDATE (editar). Devuelve el id del docente."""
    valores = (d["nombre_completo"], d["ci"], d["telefono"], d["especialidad"])
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            if id_docente is None:
                cursor.execute(
                    """INSERT INTO docente (nombre_completo, ci, telefono, especialidad)
                       VALUES (%s, %s, %s, %s) RETURNING id_docente""",
                    valores,
                )
                return cursor.fetchone()["id_docente"]
            # OJO: no tocamos id_usuario (la cuenta se maneja en el Paso 11)
            cursor.execute(
                """UPDATE docente SET nombre_completo = %s, ci = %s, telefono = %s, especialidad = %s
                   WHERE id_docente = %s""",
                valores + (id_docente,),
            )
            if cursor.rowcount != 1:
                raise LookupError("El docente ya no existe.")
            return id_docente


def _formulario_docente(valores, errores, id_docente=None):
    return render_template(
        "academico/docente_formulario.html",
        valores=valores, errores=errores, id_docente=id_docente,
    ), (400 if errores else 200)


def _procesar_docente(id_docente=None):
    datos, errores = validar_docente(request.form, id_docente)
    if not errores:
        try:
            id_guardado = guardar_docente(datos, id_docente)
        except psycopg.errors.UniqueViolation:
            errores["ci"] = "Ya existe otro docente con este CI."
        except LookupError:
            abort(404)
        else:
            flash("Docente registrado correctamente." if id_docente is None
                  else "Cambios guardados correctamente.", "exito")
            return redirect(url_for("academico.docente", id_docente=id_guardado))
    return _formulario_docente(request.form, errores, id_docente)


# ---------------------------------------------------------------------------
# DOCENTES - rutas
# ---------------------------------------------------------------------------
@bp.route("/docentes/")
@rol_requerido("Direccion")
def docentes():
    q = request.args.get("q", "").strip()[:60]
    lista = buscar_docentes(q)
    return render_template(
        "academico/docentes.html",
        docentes=lista, q=q,
        con_cuenta=sum(1 for d in lista if d["username"]),
        sin_materias=sum(1 for d in lista if not d["materias"]),
    )


@bp.route("/docentes/<int:id_docente>")
@rol_requerido("Direccion")
def docente(id_docente):
    datos = datos_docente(id_docente)
    if datos is None:
        abort(404)
    return render_template("academico/docente_ficha.html", **datos)


@bp.route("/docentes/nuevo", methods=["GET", "POST"])
@rol_requerido("Direccion")
def docente_nuevo():
    if request.method == "POST":
        return _procesar_docente()
    return _formulario_docente({}, {})


@bp.route("/docentes/<int:id_docente>/editar", methods=["GET", "POST"])
@rol_requerido("Direccion")
def docente_editar(id_docente):
    if request.method == "POST":
        return _procesar_docente(id_docente)
    actual = consultar_uno(
        "SELECT nombre_completo, ci, telefono, especialidad FROM docente WHERE id_docente = %s",
        (id_docente,),
    )
    if actual is None:
        abort(404)
    return _formulario_docente({k: v or "" for k, v in actual.items()}, {}, id_docente)


# ---------------------------------------------------------------------------
# MATERIAS - una sola página: la lista a la izquierda y el formulario
# (registrar o editar) a la derecha
# ---------------------------------------------------------------------------
def lista_materias():
    return consultar_todos(
        f"""
        SELECT m.id_materia, m.nombre, m.sigla,
               COUNT(am.id_asignacion) AS cursos,
               string_agg(DISTINCT d.nombre_completo, ', ') AS docentes
        FROM materia m
        LEFT JOIN asignacion_materia am
               ON am.id_materia = m.id_materia
              AND am.id_paralelo IN (SELECT id_paralelo FROM paralelo WHERE id_gestion = {GESTION_ACTIVA})
        LEFT JOIN docente d ON d.id_docente = am.id_docente
        GROUP BY m.id_materia, m.nombre, m.sigla
        ORDER BY m.nombre
        """
    )


def validar_materia(formulario, id_materia=None):
    errores = {}
    d = {
        "nombre": _texto(formulario, "nombre", 80),
        "sigla": _texto(formulario, "sigla", 15, mayusculas=True),
    }
    yo = id_materia or -1
    if not d["nombre"]:
        errores["nombre"] = "El nombre es obligatorio."
    # lower(...) = lower(...): "Física" y "física" se consideran la misma materia
    elif _existe("SELECT 1 FROM materia WHERE lower(nombre) = lower(%s) AND id_materia <> %s", (d["nombre"], yo)):
        errores["nombre"] = "Ya existe una materia con ese nombre."

    if not d["sigla"]:
        errores["sigla"] = "La sigla es obligatoria."
    elif not re.fullmatch(r"[A-Z0-9\-]{2,15}", d["sigla"]):
        errores["sigla"] = "Usa solo letras, números y guion, sin espacios (ej. FIS-101)."
    elif _existe("SELECT 1 FROM materia WHERE sigla = %s AND id_materia <> %s", (d["sigla"], yo)):
        errores["sigla"] = "Ya existe una materia con esa sigla."
    return d, errores


def guardar_materia(d, id_materia=None):
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            if id_materia is None:
                cursor.execute(
                    "INSERT INTO materia (nombre, sigla) VALUES (%s, %s) RETURNING id_materia",
                    (d["nombre"], d["sigla"]),
                )
                return cursor.fetchone()["id_materia"]
            cursor.execute(
                "UPDATE materia SET nombre = %s, sigla = %s WHERE id_materia = %s",
                (d["nombre"], d["sigla"], id_materia),
            )
            if cursor.rowcount != 1:
                raise LookupError("La materia ya no existe.")
            return id_materia


def _pagina_materias(valores, errores, id_materia=None):
    return render_template(
        "academico/materias.html",
        materias=lista_materias(), valores=valores, errores=errores, id_materia=id_materia,
    ), (400 if errores else 200)


def _procesar_materia(id_materia=None):
    datos, errores = validar_materia(request.form, id_materia)
    if not errores:
        try:
            guardar_materia(datos, id_materia)
        except psycopg.errors.UniqueViolation:
            errores["general"] = "El nombre o la sigla ya existen."
        except LookupError:
            abort(404)
        else:
            flash(f"Materia «{datos['nombre']}» " + ("registrada." if id_materia is None else "actualizada."), "exito")
            return redirect(url_for("academico.materias"))
    return _pagina_materias(request.form, errores, id_materia)


@bp.route("/materias/", methods=["GET", "POST"])
@rol_requerido("Direccion")
def materias():
    if request.method == "POST":
        return _procesar_materia()
    return _pagina_materias({}, {})


@bp.route("/materias/<int:id_materia>/editar", methods=["GET", "POST"])
@rol_requerido("Direccion")
def materia_editar(id_materia):
    if request.method == "POST":
        return _procesar_materia(id_materia)
    actual = consultar_uno("SELECT nombre, sigla FROM materia WHERE id_materia = %s", (id_materia,))
    if actual is None:
        abort(404)
    return _pagina_materias(actual, {}, id_materia)


# ---------------------------------------------------------------------------
# ASIGNACIONES (Paso 8B) - qué docente dicta qué materia en cada curso.
# Solo de la gestión ACTIVA. Se puede asignar y cambiar; NUNCA eliminar.
# ---------------------------------------------------------------------------
def cursos_gestion():
    """Los cursos (paralelos) de la gestión activa con cuántas materias y horas tienen."""
    return consultar_todos(
        f"""
        SELECT p.id_paralelo, n.nombre AS nivel, g.nombre || ' ' || p.letra AS curso,
               COUNT(am.id_asignacion) AS materias,
               COALESCE(SUM(am.horas_semanales), 0) AS horas
        FROM paralelo p
        JOIN grado g ON g.id_grado = p.id_grado
        JOIN nivel n ON n.id_nivel = g.id_nivel
        LEFT JOIN asignacion_materia am ON am.id_paralelo = p.id_paralelo
        WHERE p.id_gestion = {GESTION_ACTIVA}
        GROUP BY p.id_paralelo, n.id_nivel, n.nombre, g.numero_orden, g.nombre, p.letra
        ORDER BY n.id_nivel, g.numero_orden, p.letra
        """
    )


def asignaciones_del_curso(id_paralelo):
    return consultar_todos(
        """
        SELECT am.id_asignacion, m.nombre AS materia, m.sigla, am.id_docente,
               d.nombre_completo AS docente, am.horas_semanales,
               (SELECT COUNT(*) FROM calificacion c WHERE c.id_asignacion = am.id_asignacion) AS notas,
               (SELECT COUNT(*) FROM asistencia a WHERE a.id_asignacion = am.id_asignacion) AS asistencias
        FROM asignacion_materia am
        JOIN materia m ON m.id_materia = am.id_materia
        JOIN docente d ON d.id_docente = am.id_docente
        WHERE am.id_paralelo = %s
        ORDER BY m.nombre
        """,
        (id_paralelo,),
    )


def _horas(texto):
    """Horas semanales: vacío = None (la BD lo permite); si no, un entero de 1 a 40."""
    texto = (texto or "").strip()
    if not texto:
        return None, None
    if not texto.isdigit() or not 1 <= int(texto) <= 40:
        return None, "Las horas semanales deben ser un número entre 1 y 40."
    return int(texto), None


def _docente_valido(formulario):
    id_docente = formulario.get("id_docente", "")
    if not id_docente.isdigit() or not _existe("SELECT 1 FROM docente WHERE id_docente = %s", (int(id_docente),)):
        return None
    return int(id_docente)


def _volver_al_curso(id_paralelo):
    return redirect(url_for("academico.asignaciones", curso=id_paralelo))


@bp.route("/asignaciones/")
@rol_requerido("Direccion")
def asignaciones():
    cursos = cursos_gestion()
    pedido = request.args.get("curso", "")
    curso = next((c for c in cursos if str(c["id_paralelo"]) == pedido), cursos[0] if cursos else None)
    if curso is None:
        return render_template("academico/asignaciones.html", cursos=[], curso=None)
    filas = asignaciones_del_curso(curso["id_paralelo"])
    ya_asignadas = {f["sigla"] for f in filas}
    return render_template(
        "academico/asignaciones.html",
        cursos=cursos, curso=curso, filas=filas,
        materias_libres=[m for m in lista_materias() if m["sigla"] not in ya_asignadas],
        docentes=consultar_todos("SELECT id_docente, nombre_completo, especialidad FROM docente ORDER BY nombre_completo"),
    )


@bp.route("/asignaciones/nueva", methods=["POST"])
@rol_requerido("Direccion")
def asignacion_nueva():
    """INSERT: agrega una materia a un curso con su docente."""
    id_paralelo = request.form.get("curso", "")
    curso = next((c for c in cursos_gestion() if str(c["id_paralelo"]) == id_paralelo), None)
    if curso is None:
        abort(404)
    id_materia = request.form.get("id_materia", "")
    id_docente = _docente_valido(request.form)
    horas, error_horas = _horas(request.form.get("horas_semanales"))
    if not id_materia.isdigit() or not _existe("SELECT 1 FROM materia WHERE id_materia = %s", (int(id_materia),)):
        flash("Elige la materia que quieres agregar.", "error")
    elif id_docente is None:
        flash("Elige el docente que dictará la materia.", "error")
    elif error_horas:
        flash(error_horas, "error")
    else:
        try:
            with obtener_conexion() as conexion:
                conexion.execute(
                    """INSERT INTO asignacion_materia (id_paralelo, id_materia, id_docente, horas_semanales)
                       VALUES (%s, %s, %s, %s)""",
                    (curso["id_paralelo"], int(id_materia), id_docente, horas),
                )
        except psycopg.errors.UniqueViolation:
            # La regla UNIQUE (id_paralelo, id_materia) de tu tabla: una materia una sola vez por curso
            flash("Esa materia ya está asignada en este curso.", "error")
        else:
            flash(f"Materia agregada a {curso['curso']}.", "exito")
    return _volver_al_curso(curso["id_paralelo"])


@bp.route("/asignaciones/<int:id_asignacion>/editar", methods=["POST"])
@rol_requerido("Direccion")
def asignacion_editar(id_asignacion):
    """UPDATE: cambia el docente y/o las horas. Las notas y asistencias NO se tocan."""
    actual = consultar_uno(
        f"""SELECT am.id_asignacion, am.id_paralelo, m.nombre AS materia
            FROM asignacion_materia am
            JOIN paralelo p ON p.id_paralelo = am.id_paralelo
            JOIN materia m  ON m.id_materia = am.id_materia
            WHERE am.id_asignacion = %s AND p.id_gestion = {GESTION_ACTIVA}""",
        (id_asignacion,),
    )
    if actual is None:      # no existe o es de una gestión pasada (esas no se modifican)
        abort(404)
    id_docente = _docente_valido(request.form)
    horas, error_horas = _horas(request.form.get("horas_semanales"))
    if id_docente is None:
        flash("Elige un docente de la lista.", "error")
    elif error_horas:
        flash(error_horas, "error")
    else:
        with obtener_conexion() as conexion:
            conexion.execute(
                "UPDATE asignacion_materia SET id_docente = %s, horas_semanales = %s WHERE id_asignacion = %s",
                (id_docente, horas, id_asignacion),
            )
        flash(f"«{actual['materia']}» actualizada.", "exito")
    return _volver_al_curso(actual["id_paralelo"])
