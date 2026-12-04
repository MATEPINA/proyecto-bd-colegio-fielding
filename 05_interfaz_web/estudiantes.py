"""
estudiantes.py - Módulo de Estudiantes (Blueprint)

Paso 5A: LISTA de estudiantes con buscador, filtros y paginación.
Este archivo SOLO LEE la base de datos (únicamente consultas SELECT).

Paso 5B: FICHA de un estudiante (datos, tutor, inscripciones y estado de cuenta).

Rutas que crea (todas empiezan con /estudiantes por el url_prefix):
  /estudiantes/        → página HTML con la tabla  (templates/estudiantes/lista.html)
  /estudiantes/api     → los mismos datos en JSON  (para la búsqueda en vivo)
  /estudiantes/3       → ficha del estudiante 3     (templates/estudiantes/ficha.html)

Paso 5C: FORMULARIOS para registrar y editar (estos SÍ escriben en la BD):
  /estudiantes/nuevo      → INSERT en estudiante (y en tutor si es un tutor nuevo)
  /estudiantes/3/editar   → UPDATE de estudiante (y INSERT en tutor si es nuevo)
  Nunca se hace DELETE: un estudiante se "retira" desde su inscripción.

Las dos rutas usan la MISMA función, buscar_estudiantes(), así la página
y la API nunca muestran resultados distintos.

Quién puede entrar: solo Dirección y Secretaría/Caja.
Un Docente que escriba /estudiantes en el navegador recibe el error 403.
"""

from datetime import date
from math import ceil

import psycopg
from flask import (Blueprint, abort, flash, jsonify, redirect, render_template,
                   request, url_for)

from auth import rol_requerido
from db import consultar_todos, consultar_uno, hoy_bolivia, obtener_conexion

# url_prefix: todas las rutas de este archivo empiezan con /estudiantes
bp = Blueprint("estudiantes", __name__, url_prefix="/estudiantes")

POR_PAGINA = 10

# "Lista blanca": los únicos estados que aceptamos en el filtro.
# Si alguien escribe otra cosa en la dirección, simplemente se ignora.
ESTADOS_VALIDOS = ["Activo", "Retirado", "Concluido", "Oyente"]

# Subconsulta reutilizable: el id de la gestión activa (ej. la de 2026).
GESTION_ACTIVA = (
    "(SELECT id_gestion FROM gestion WHERE estado = 'Activa' "
    "ORDER BY anio DESC LIMIT 1)"
)


# ---------------------------------------------------------------------------
# 1. Leer los filtros que llegan en la dirección (?q=...&nivel=...)
# ---------------------------------------------------------------------------
def _numero_o_none(texto):
    """'3' → 3.  '' o 'abc' → None.  Así nunca llega basura al SQL."""
    try:
        return int(texto)
    except (TypeError, ValueError):
        return None


def leer_filtros():
    """
    Ejemplo: /estudiantes/?q=sotar&nivel=2&curso=&estado=Activo&pagina=1
    devuelve {"q": "sotar", "nivel": 2, "curso": None, "estado": "Activo", "pagina": 1}
    """
    estado = request.args.get("estado", "")
    pagina = _numero_o_none(request.args.get("pagina")) or 1
    return {
        "q": request.args.get("q", "").strip()[:60],  # máximo 60 letras
        "nivel": _numero_o_none(request.args.get("nivel")),
        "curso": _numero_o_none(request.args.get("curso")),
        "estado": estado if estado in ESTADOS_VALIDOS else "",
        "pagina": max(pagina, 1),
    }


def _escapar_like(texto):
    r"""
    En ILIKE, el % significa "cualquier cosa" y el _ "una letra cualquiera".
    Si alguien busca literalmente "50%", los "escapamos" con \ para que
    se busquen tal cual y no como comodines.
    """
    return texto.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")


# ---------------------------------------------------------------------------
# 2. La búsqueda (el corazón del módulo)
# ---------------------------------------------------------------------------
def buscar_estudiantes(filtros):
    """
    Arma el WHERE según los filtros que el usuario llenó.
    IMPORTANTE: el texto del usuario NUNCA se pega dentro del SQL.
    Solo agregamos marcadores %s y los valores van aparte, en "parametros".
    """
    condiciones = []
    parametros = []

    if filtros["q"]:
        patron = f"%{_escapar_like(filtros['q'])}%"   # ej. "%sotar%"
        condiciones.append(
            "(e.nombre_completo ILIKE %s OR e.ci ILIKE %s OR e.rude ILIKE %s)"
        )
        parametros += [patron, patron, patron]

    if filtros["nivel"]:
        condiciones.append("n.id_nivel = %s")
        parametros.append(filtros["nivel"])

    if filtros["curso"]:
        condiciones.append("p.id_paralelo = %s")
        parametros.append(filtros["curso"])

    if filtros["estado"]:
        condiciones.append("i.estado = %s")
        parametros.append(filtros["estado"])

    # Si no hay filtros, "TRUE" deja pasar a todos.
    where = " AND ".join(condiciones) if condiciones else "TRUE"

    # LEFT JOIN: si un estudiante aún no tiene inscripción en la gestión
    # activa, igual aparece en la lista (con curso y estado vacíos).
    desde = f"""
        FROM estudiante e
        JOIN tutor t            ON t.id_tutor = e.id_tutor
        LEFT JOIN inscripcion i ON i.id_estudiante = e.id_estudiante
                               AND i.id_gestion = {GESTION_ACTIVA}
        LEFT JOIN paralelo p    ON p.id_paralelo = i.id_paralelo
        LEFT JOIN grado g       ON g.id_grado = p.id_grado
        LEFT JOIN nivel n       ON n.id_nivel = g.id_nivel
        WHERE {where}
    """

    # a) ¿Cuántos resultados hay en total? (para saber cuántas páginas)
    total = consultar_uno(f"SELECT COUNT(*) AS total {desde}", parametros)["total"]
    paginas = max(ceil(total / POR_PAGINA), 1)
    pagina = min(filtros["pagina"], paginas)   # si piden la página 99, damos la última

    # b) Solo los 10 de la página actual (LIMIT = cuántos, OFFSET = cuántos saltar)
    estudiantes = consultar_todos(
        f"""
        SELECT e.id_estudiante,
               e.nombre_completo,
               e.ci,
               e.rude,
               e.genero,
               t.nombre_completo AS tutor,
               t.telefono        AS telefono_tutor,
               n.nombre          AS nivel,
               g.nombre || ' ' || p.letra AS curso,
               i.estado          AS estado_inscripcion
        {desde}
        ORDER BY e.nombre_completo
        LIMIT %s OFFSET %s
        """,
        parametros + [POR_PAGINA, (pagina - 1) * POR_PAGINA],
    )

    return {
        "estudiantes": estudiantes,
        "total": total,
        "pagina": pagina,
        "paginas": paginas,
        "por_pagina": POR_PAGINA,
    }


def opciones_de_filtros():
    """Lo que se muestra en las listas desplegables de los filtros."""
    niveles = consultar_todos("SELECT id_nivel, nombre FROM nivel ORDER BY id_nivel")
    cursos = consultar_todos(
        f"""
        SELECT p.id_paralelo, g.id_nivel, g.nombre || ' ' || p.letra AS nombre
        FROM paralelo p
        JOIN grado g ON g.id_grado = p.id_grado
        WHERE p.id_gestion = {GESTION_ACTIVA}
        ORDER BY g.id_nivel, g.numero_orden, p.letra
        """
    )
    return {"niveles": niveles, "cursos": cursos, "estados": ESTADOS_VALIDOS}


# ---------------------------------------------------------------------------
# 3. Las rutas
# ---------------------------------------------------------------------------
@bp.route("/")
@rol_requerido("Direccion", "Secretaria_Caja")   # ← candado por rol
def lista():
    filtros = leer_filtros()
    return render_template(
        "estudiantes/lista.html",
        resultado=buscar_estudiantes(filtros),
        filtros=filtros,
        opciones=opciones_de_filtros(),
    )


@bp.route("/api")
@rol_requerido("Direccion", "Secretaria_Caja")
def api_lista():
    # Mismos filtros, misma búsqueda; solo cambia el formato de salida.
    return jsonify(buscar_estudiantes(leer_filtros()))


# ---------------------------------------------------------------------------
# 4. FICHA de un estudiante (Paso 5B) - solo lectura
# ---------------------------------------------------------------------------
# Nombres de los meses escolares (mes_numero va de 2 = febrero a 11 = noviembre)
MESES = {2: "Febrero", 3: "Marzo", 4: "Abril", 5: "Mayo", 6: "Junio",
         7: "Julio", 8: "Agosto", 9: "Septiembre", 10: "Octubre", 11: "Noviembre"}


def datos_ficha(id_estudiante):
    """
    Reúne todo lo que se muestra en la ficha.
    Devuelve None si el estudiante no existe (la ruta mostrará el error 404).
    """
    # a) Datos personales + tutor (una fila)
    estudiante = consultar_uno(
        """
        SELECT e.id_estudiante, e.nombre_completo, e.genero, e.fecha_nacimiento,
               DATE_PART('year', AGE(e.fecha_nacimiento))::int AS edad,
               e.lugar_nacimiento, e.direccion_actual, e.ci, e.rude,
               t.id_tutor, t.nombre_completo AS tutor, t.parentesco,
               t.ci AS ci_tutor, t.telefono AS telefono_tutor
        FROM estudiante e
        JOIN tutor t ON t.id_tutor = e.id_tutor
        WHERE e.id_estudiante = %s
        """,
        (id_estudiante,),
    )
    if estudiante is None:
        return None

    # b) Hermanos: otros estudiantes con el mismo tutor
    hermanos = consultar_todos(
        f"""
        SELECT e.id_estudiante, e.nombre_completo,
               g.nombre || ' ' || p.letra AS curso
        FROM estudiante e
        LEFT JOIN inscripcion i ON i.id_estudiante = e.id_estudiante
                               AND i.id_gestion = {GESTION_ACTIVA}
        LEFT JOIN paralelo p    ON p.id_paralelo = i.id_paralelo
        LEFT JOIN grado g       ON g.id_grado = p.id_grado
        WHERE e.id_tutor = %s AND e.id_estudiante <> %s
        ORDER BY e.nombre_completo
        """,
        (estudiante["id_tutor"], id_estudiante),
    )

    # c) Historial de inscripciones (la más reciente primero)
    inscripciones = consultar_todos(
        """
        SELECT i.id_inscripcion, ge.anio AS gestion, n.nombre AS nivel,
               g.nombre || ' ' || p.letra AS curso,
               i.fecha_inscripcion, i.mes_inicio, i.orden_hermano,
               i.porcentaje_descuento, i.estado, i.fecha_retiro
        FROM inscripcion i
        JOIN gestion ge ON ge.id_gestion = i.id_gestion
        JOIN paralelo p ON p.id_paralelo = i.id_paralelo
        JOIN grado g    ON g.id_grado = p.id_grado
        JOIN nivel n    ON n.id_nivel = g.id_nivel
        WHERE i.id_estudiante = %s
        ORDER BY ge.anio DESC
        """,
        (id_estudiante,),
    )

    # d) Estado de cuenta de la inscripción más reciente
    actual = inscripciones[0] if inscripciones else None
    resumen_cuenta, cargos, pagos = None, [], []
    if actual:
        # Totales: usamos tu vista vw_estado_cuenta_estudiantes
        resumen_cuenta = consultar_uno(
            """
            SELECT total_exigible_bs, total_pagado_bs, saldo_pendiente_bs
            FROM vw_estado_cuenta_estudiantes
            WHERE id_inscripcion = %s
            """,
            (actual["id_inscripcion"],),
        )
        # Cada cuota (matrícula, mensualidades, extras)
        cargos = consultar_todos(
            """
            SELECT c.id_cargo, cc.nombre AS concepto, cc.tipo_concepto,
                   c.mes_numero, c.fecha_vencimiento, c.monto_base,
                   c.descuento_hermano + c.descuento_anticipado AS descuentos,
                   c.monto_final, c.saldo_pendiente, c.estado
            FROM cargo_estudiante c
            JOIN concepto_cobro cc ON cc.id_concepto = c.id_concepto
            WHERE c.id_inscripcion = %s
            ORDER BY c.fecha_vencimiento, cc.tipo_concepto
            """,
            (actual["id_inscripcion"],),
        )
        # Pagos hechos a esas cuotas (qué recibo pagó qué cuota)
        pagos = consultar_todos(
            """
            SELECT r.id_recibo, r.numero_recibo, r.fecha_emision, r.metodo_pago,
                   cc.nombre AS concepto, c.mes_numero, d.monto_abonado
            FROM detalle_recibo d
            JOIN recibo r           ON r.id_recibo = d.id_recibo
            JOIN cargo_estudiante c ON c.id_cargo = d.id_cargo
            JOIN concepto_cobro cc  ON cc.id_concepto = c.id_concepto
            WHERE c.id_inscripcion = %s
            ORDER BY r.fecha_emision DESC
            """,
            (actual["id_inscripcion"],),
        )

    # ¿Ya está inscrito en la gestión activa? (si no, la ficha muestra "Inscribir")
    inscrito_gestion_activa = consultar_uno(
        f"SELECT 1 FROM inscripcion WHERE id_estudiante = %s AND id_gestion = {GESTION_ACTIVA}",
        (id_estudiante,),
    ) is not None

    return {
        "estudiante": estudiante,
        "inscrito_gestion_activa": inscrito_gestion_activa,
        "hermanos": hermanos,
        "inscripciones": inscripciones,
        "actual": actual,
        "resumen_cuenta": resumen_cuenta,
        "cargos": cargos,
        "pagos": pagos,
    }


# <int:id_estudiante> = la parte de la dirección que cambia.
# Ej: /estudiantes/3 → id_estudiante = 3.  "int:" hace que Flask solo acepte
# números: /estudiantes/abc da 404 automáticamente, sin llegar al SQL.
@bp.route("/<int:id_estudiante>")
@rol_requerido("Direccion", "Secretaria_Caja")
def ficha(id_estudiante):
    datos = datos_ficha(id_estudiante)
    if datos is None:
        abort(404)   # no existe ese estudiante → página "no encontrada"
    return render_template("estudiantes/ficha.html", **datos, meses=MESES)


# ---------------------------------------------------------------------------
# 5. FORMULARIOS: registrar y editar (Paso 5C) - ESTOS SÍ ESCRIBEN EN LA BD
# ---------------------------------------------------------------------------
PARENTESCOS = ["Madre", "Padre", "Tutor", "Abuelo/a", "Tío/a", "Hermano/a"]


def _texto(formulario, campo, maximo, mayusculas=False):
    """Limpia un campo: quita espacios de más, corta al largo máximo de la BD.
    Si queda vacío devuelve None (en la BD se guarda NULL)."""
    valor = " ".join(formulario.get(campo, "").split())[:maximo]
    if mayusculas:
        valor = valor.upper()
    return valor or None


def _existe(sql, parametros):
    """True si la consulta encuentra al menos una fila."""
    return consultar_uno(sql, parametros) is not None


def validar_formulario(formulario, id_estudiante=None):
    """
    Revisa TODO lo que llegó del formulario ANTES de tocar la base de datos.
    Devuelve (datos_limpios, errores). Si "errores" está vacío, se puede guardar.
    id_estudiante: None al registrar; el id al editar (para no compararse consigo mismo).
    """
    errores = {}
    d = {
        "nombre_completo": _texto(formulario, "nombre_completo", 120, mayusculas=True),
        "genero": formulario.get("genero") or None,
        "lugar_nacimiento": _texto(formulario, "lugar_nacimiento", 60),
        "direccion_actual": _texto(formulario, "direccion_actual", 200, mayusculas=True),
        "ci": _texto(formulario, "ci", 25, mayusculas=True),
        "rude": _texto(formulario, "rude", 30),
        "fecha_nacimiento": None,
        "tutor_modo": formulario.get("tutor_modo", "existente"),
    }

    # --- Estudiante ---
    if not d["nombre_completo"]:
        errores["nombre_completo"] = "El nombre completo es obligatorio."
    elif len(d["nombre_completo"].split()) < 2:
        errores["nombre_completo"] = "Escribe al menos un apellido y un nombre."

    if d["genero"] not in (None, "M", "F"):
        errores["genero"] = "Elige Masculino o Femenino."

    texto_fecha = formulario.get("fecha_nacimiento", "").strip()
    if texto_fecha:
        try:
            d["fecha_nacimiento"] = date.fromisoformat(texto_fecha)   # "2015-03-20"
        except ValueError:
            errores["fecha_nacimiento"] = "La fecha no es válida."
        else:
            edad = (hoy_bolivia() - d["fecha_nacimiento"]).days // 365
            if d["fecha_nacimiento"] > hoy_bolivia():
                errores["fecha_nacimiento"] = "La fecha de nacimiento no puede ser futura."
            elif not 2 <= edad <= 25:
                errores["fecha_nacimiento"] = f"La edad calculada ({edad} años) no corresponde a un estudiante."

    # "id_estudiante <> %s" con -1 al registrar: así la misma consulta sirve para los dos casos
    yo = id_estudiante or -1
    if d["ci"] and _existe("SELECT 1 FROM estudiante WHERE ci = %s AND id_estudiante <> %s", (d["ci"], yo)):
        errores["ci"] = "Ya existe otro estudiante con este CI."

    if d["rude"]:
        if not d["rude"].isdigit():
            errores["rude"] = "El RUDE solo lleva números."
        elif _existe("SELECT 1 FROM estudiante WHERE rude = %s AND id_estudiante <> %s", (d["rude"], yo)):
            errores["rude"] = "Ya existe otro estudiante con este RUDE."

    # --- Tutor: uno que ya existe, o uno nuevo ---
    if d["tutor_modo"] == "nuevo":
        d["tutor"] = {
            "nombre_completo": _texto(formulario, "tutor_nombre", 120, mayusculas=True),
            "parentesco": formulario.get("tutor_parentesco") or "Tutor",
            "ci": _texto(formulario, "tutor_ci", 25, mayusculas=True),
            "telefono": _texto(formulario, "tutor_telefono", 50),
        }
        if not d["tutor"]["nombre_completo"]:
            errores["tutor_nombre"] = "El nombre del tutor es obligatorio."
        if d["tutor"]["parentesco"] not in PARENTESCOS:
            errores["tutor_parentesco"] = "Elige un parentesco de la lista."
        if d["tutor"]["ci"] and _existe("SELECT 1 FROM tutor WHERE ci = %s", (d["tutor"]["ci"],)):
            errores["tutor_ci"] = "Ya existe un tutor con este CI: elígelo en «Tutor registrado»."
    else:
        d["tutor_modo"] = "existente"
        try:
            d["id_tutor"] = int(formulario.get("id_tutor", ""))
        except ValueError:
            d["id_tutor"] = None
        if not d["id_tutor"] or not _existe("SELECT 1 FROM tutor WHERE id_tutor = %s", (d["id_tutor"],)):
            errores["id_tutor"] = "Elige el tutor de la lista."

    return d, errores


def guardar_estudiante(d, id_estudiante=None):
    """
    Escribe en la BD dentro de UNA TRANSACCIÓN ("todo o nada"):
    si se crea un tutor nuevo y luego falla el estudiante, el tutor
    tampoco queda guardado. Devuelve el id del estudiante.
    """
    # "with obtener_conexion()": al salir sin errores hace COMMIT (guarda);
    # si ocurre cualquier error hace ROLLBACK (deshace todo).
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            id_tutor = d.get("id_tutor")
            if d["tutor_modo"] == "nuevo":
                t = d["tutor"]
                cursor.execute(
                    """
                    INSERT INTO tutor (nombre_completo, parentesco, ci, telefono)
                    VALUES (%s, %s, %s, %s)
                    RETURNING id_tutor
                    """,
                    (t["nombre_completo"], t["parentesco"], t["ci"], t["telefono"]),
                )
                id_tutor = cursor.fetchone()["id_tutor"]   # RETURNING nos da el id nuevo

            valores = (id_tutor, d["nombre_completo"], d["genero"], d["fecha_nacimiento"],
                       d["lugar_nacimiento"], d["direccion_actual"], d["ci"], d["rude"])

            if id_estudiante is None:
                cursor.execute(
                    """
                    INSERT INTO estudiante (id_tutor, nombre_completo, genero, fecha_nacimiento,
                                            lugar_nacimiento, direccion_actual, ci, rude)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id_estudiante
                    """,
                    valores,
                )
                return cursor.fetchone()["id_estudiante"]

            cursor.execute(
                """
                UPDATE estudiante
                SET id_tutor = %s, nombre_completo = %s, genero = %s, fecha_nacimiento = %s,
                    lugar_nacimiento = %s, direccion_actual = %s, ci = %s, rude = %s
                WHERE id_estudiante = %s
                """,
                valores + (id_estudiante,),
            )
            if cursor.rowcount != 1:     # nadie con ese id: se deshace todo
                raise LookupError("El estudiante ya no existe.")
            return id_estudiante


def _mostrar_formulario(valores, errores, id_estudiante=None):
    tutores = consultar_todos(
        "SELECT id_tutor, nombre_completo, parentesco, telefono FROM tutor ORDER BY nombre_completo"
    )
    return render_template(
        "estudiantes/formulario.html",
        valores=valores, errores=errores, tutores=tutores,
        parentescos=PARENTESCOS, id_estudiante=id_estudiante,
    ), (400 if errores else 200)


def _procesar(id_estudiante=None):
    """Lógica común de 'nuevo' y 'editar' cuando llega el formulario (POST)."""
    datos, errores = validar_formulario(request.form, id_estudiante)
    if not errores:
        try:
            id_guardado = guardar_estudiante(datos, id_estudiante)
        except psycopg.errors.UniqueViolation:
            # Red de seguridad: la BD rechazó un CI/RUDE repetido (ej. dos
            # personas guardando al mismo tiempo). No se guardó nada.
            errores["general"] = "El CI o el RUDE ya está registrado. Revisa los datos."
        except LookupError:
            abort(404)
        else:
            flash("Estudiante registrado correctamente." if id_estudiante is None
                  else "Cambios guardados correctamente.", "exito")
            # Patrón "Post/Redirect/Get": tras guardar, redirigimos a la ficha.
            # Así, si el usuario presiona F5, no se vuelve a enviar el formulario.
            return redirect(url_for("estudiantes.ficha", id_estudiante=id_guardado))
    # Hubo errores: mostramos el formulario otra vez con lo que escribió.
    return _mostrar_formulario(request.form, errores, id_estudiante)


@bp.route("/nuevo", methods=["GET", "POST"])
@rol_requerido("Direccion", "Secretaria_Caja")
def nuevo():
    if request.method == "POST":
        return _procesar()
    return _mostrar_formulario({"tutor_modo": "existente"}, {})


@bp.route("/<int:id_estudiante>/editar", methods=["GET", "POST"])
@rol_requerido("Direccion", "Secretaria_Caja")
def editar(id_estudiante):
    if request.method == "POST":
        return _procesar(id_estudiante)

    actual = consultar_uno(
        """
        SELECT id_tutor, nombre_completo, genero, fecha_nacimiento,
               lugar_nacimiento, direccion_actual, ci, rude
        FROM estudiante WHERE id_estudiante = %s
        """,
        (id_estudiante,),
    )
    if actual is None:
        abort(404)
    valores = {k: ("" if v is None else str(v)) for k, v in actual.items()}  # fecha → "2015-03-20"
    valores["tutor_modo"] = "existente"
    return _mostrar_formulario(valores, {}, id_estudiante)
