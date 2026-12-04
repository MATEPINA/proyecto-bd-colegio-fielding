"""
notas.py - Módulo de CALIFICACIONES, ASISTENCIA y TRIMESTRES

Paso 9A: CALIFICACIONES → el docente elige una de SUS materias y un trimestre,
         y llena la planilla de todo el curso. Se guarda en UNA transacción.
Paso 9B: ASISTENCIA → por materia y fecha: Presente / Falta / Atraso / Licencia.
Paso 9C: TRIMESTRES → Dirección cierra o reabre cada trimestre (RN10).

Reglas (de tus scripts SQL y lo acordado contigo):
  - Nota trimestral = Ser (0-10) + Saber (0-45) + Hacer (0-40) + Decidir (0-10)
    + Autoevaluación (0-5), y no puede pasar de 100. Se aprueba con 51 o más.
  - "Aprobó con recuperación": solo si la nota final es 51 o más.
  - RN09: Inicial no lleva números, sino una valoración literal (4 niveles).
  - RN10: un trimestre CERRADO es de solo lectura para todos. Dirección lo
    puede reabrir (Paso 9C).
  - Nunca se borra una nota: solo se registra o se corrige.

Quién entra:
  - Docente: SOLO sus propias materias (las de su id_usuario).
  - Dirección: todas las materias de la gestión activa.
"""

from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from auth import rol_requerido
from db import consultar_todos, consultar_uno, hoy_bolivia, obtener_conexion
from estudiantes import GESTION_ACTIVA

bp = Blueprint("notas", __name__)

# Dimensiones de la nota: (campo en la BD, nombre corto, nota máxima)
DIMENSIONES = [
    ("nota_ser", "Ser", Decimal("10")),
    ("nota_saber", "Saber", Decimal("45")),
    ("nota_hacer", "Hacer", Decimal("40")),
    ("nota_decidir", "Decidir", Decimal("10")),
    ("nota_autoevaluacion", "Autoev.", Decimal("5")),
]
NOTA_MAXIMA = Decimal("100")
NOTA_APROBACION = Decimal("51")
VALORACIONES_INICIAL = ["Desarrollo Inicial", "Desarrollo en Proceso",
                        "Desarrollo Óptimo", "Desarrollo Pleno"]
EN_CURSO = ("Activo", "Oyente")


# ---------------------------------------------------------------------------
# CONTROL DE ACCESO: qué materias puede ver cada usuario
# ---------------------------------------------------------------------------
def _filtro_usuario():
    """
    Devuelve (condición SQL, parámetros) según quién entró:
    Dirección ve todo; un Docente solo las asignaciones donde ÉL es el docente.
    """
    if g.usuario["rol"] == "Direccion":
        return "TRUE", []
    return "d.id_usuario = %s", [g.usuario["id_usuario"]]


SELECT_ASIGNACION = f"""
    SELECT am.id_asignacion, am.id_paralelo, m.nombre AS materia, m.sigla,
           d.nombre_completo AS docente, n.nombre AS nivel,
           g.nombre || ' ' || p.letra AS curso, n.id_nivel, g.numero_orden
    FROM asignacion_materia am
    JOIN materia m  ON m.id_materia = am.id_materia
    JOIN docente d  ON d.id_docente = am.id_docente
    JOIN paralelo p ON p.id_paralelo = am.id_paralelo
    JOIN grado g    ON g.id_grado = p.id_grado
    JOIN nivel n    ON n.id_nivel = g.id_nivel
    WHERE p.id_gestion = {GESTION_ACTIVA}
"""


def mis_asignaciones():
    """
    Las materias que el usuario puede ver, con cuántos estudiantes, notas (del
    trimestre por defecto) y clases con asistencia tiene cada una.
    TODO en UNA consulta: antes se hacía una consulta por materia y, con las 215
    materias reales, la página de Dirección tardaba más de 20 segundos.
    """
    condicion, parametros = _filtro_usuario()
    abierto = periodo_por_defecto()
    return consultar_todos(
        f"""
        SELECT a.*,
               (SELECT COUNT(*) FROM inscripcion i
                 WHERE i.id_paralelo = a.id_paralelo AND i.estado = ANY(%s)) AS estudiantes,
               (SELECT COUNT(*) FROM inscripcion i
                  JOIN calificacion c ON c.id_inscripcion = i.id_inscripcion
                 WHERE i.id_paralelo = a.id_paralelo AND i.estado = ANY(%s)
                   AND c.id_asignacion = a.id_asignacion AND c.id_periodo = %s) AS con_nota,
               COALESCE(x.clases, 0) AS clases
        FROM ({SELECT_ASIGNACION} AND {condicion}) a
        LEFT JOIN (SELECT id_asignacion, COUNT(DISTINCT fecha) AS clases
                   FROM asistencia GROUP BY id_asignacion) x ON x.id_asignacion = a.id_asignacion
        ORDER BY a.id_nivel, a.numero_orden, a.curso, a.materia
        """,
        [list(EN_CURSO), list(EN_CURSO), abierto["id_periodo"] if abierto else None] + parametros,
    )


def obtener_asignacion(id_asignacion):
    """La asignación SOLO si el usuario tiene permiso; si no, None (→ 404)."""
    condicion, parametros = _filtro_usuario()
    return consultar_uno(
        f"{SELECT_ASIGNACION} AND am.id_asignacion = %s AND {condicion}",
        [id_asignacion] + parametros,
    )


# ---------------------------------------------------------------------------
# Trimestres (periodos) de la gestión activa
# ---------------------------------------------------------------------------
def periodos():
    return consultar_todos(
        f"""SELECT id_periodo, nombre, numero_periodo, fecha_inicio, fecha_fin, estado
            FROM periodo WHERE id_gestion = {GESTION_ACTIVA} ORDER BY numero_periodo"""
    )


def periodo_por_defecto():
    """El último trimestre ABIERTO; si todos están cerrados, el último."""
    lista = periodos()
    abiertos = [p for p in lista if p["estado"] == "Abierto"]
    return (abiertos or lista or [None])[-1]


# ---------------------------------------------------------------------------
# La planilla: estudiantes del curso + sus notas de ese trimestre
# ---------------------------------------------------------------------------
def planilla(asignacion, id_periodo):
    """
    Estudiantes en curso (Activo u Oyente) del curso. Los retirados solo
    aparecen si ya tenían nota en ese trimestre (y no se pueden editar).
    """
    filas = consultar_todos(
        """
        SELECT i.id_inscripcion, e.nombre_completo, i.estado,
               c.id_calificacion, c.nota_ser, c.nota_saber, c.nota_hacer,
               c.nota_decidir, c.nota_autoevaluacion, c.nota_trimestral,
               c.valoracion_literal, c.tuvo_recuperacion
        FROM inscripcion i
        JOIN estudiante e ON e.id_estudiante = i.id_estudiante
        LEFT JOIN calificacion c ON c.id_inscripcion = i.id_inscripcion
                                AND c.id_asignacion = %s AND c.id_periodo = %s
        WHERE i.id_paralelo = %s
          AND (i.estado = ANY(%s) OR c.id_calificacion IS NOT NULL)
        ORDER BY e.nombre_completo
        """,
        (asignacion["id_asignacion"], id_periodo, asignacion["id_paralelo"], list(EN_CURSO)),
    )
    for f in filas:
        f["editable"] = f["estado"] in EN_CURSO
    return filas


def _leer_numero(texto):
    """'38', '38.5' o '38,5' → Decimal. '' → None. Inválido → 'error'."""
    texto = (texto or "").strip().replace(",", ".")
    if not texto:
        return None
    try:
        valor = Decimal(texto)
    except InvalidOperation:
        return "error"
    if not valor.is_finite() or valor != valor.quantize(Decimal("0.01")):
        return "error"
    return valor


def calcular_notas(asignacion, filas, formulario):
    """
    Revisa la planilla enviada y arma la lista de notas que CAMBIARON.
    Devuelve (cambios, errores). errores = {id_inscripcion: "mensaje"}.
    """
    es_inicial = asignacion["nivel"] == "Inicial"
    cambios, errores = [], {}
    for f in filas:
        if not f["editable"]:
            continue
        ide = f["id_inscripcion"]
        nombre = f["nombre_completo"]
        ya_tenia = f["id_calificacion"] is not None

        if es_inicial:
            literal = formulario.get(f"literal_{ide}", "").strip()
            if not literal:
                if ya_tenia:
                    errores[ide] = f"{nombre}: una valoración ya registrada no se puede dejar vacía."
                continue
            # Se acepta uno de los 4 niveles, o dejar tal cual la frase que ya tenía
            # (los cuadernos reales cargados traen frases descriptivas).
            if literal not in VALORACIONES_INICIAL and literal != f["valoracion_literal"]:
                errores[ide] = f"{nombre}: elige una valoración de la lista."
                continue
            nueva = {"literal": literal, "notas": {campo: None for campo, _, _ in DIMENSIONES},
                     "total": None, "recuperacion": False}
            if literal != f["valoracion_literal"]:
                cambios.append({"id_inscripcion": ide, **nueva})
            continue

        # --- Primaria y Secundaria: las 5 dimensiones ---
        valores = {campo: _leer_numero(formulario.get(f"{campo}_{ide}")) for campo, _, _ in DIMENSIONES}
        if all(v is None for v in valores.values()):
            if ya_tenia:
                errores[ide] = f"{nombre}: una nota ya registrada no se puede dejar vacía (solo corregir)."
            continue
        problema = None
        for campo, corto, maximo in DIMENSIONES:
            v = valores[campo]
            if v is None:
                problema = f"falta la nota de {corto}"
            elif v == "error":
                problema = f"{corto} no es un número válido"
            elif not (0 <= v <= maximo):
                problema = f"{corto} debe estar entre 0 y {maximo}"
            if problema:
                break
        if problema:
            errores[ide] = f"{nombre}: {problema}."
            continue
        total = sum(valores.values())
        if total > NOTA_MAXIMA:
            errores[ide] = f"{nombre}: la suma da {total} y no puede pasar de 100."
            continue
        recuperacion = formulario.get(f"rec_{ide}") == "1"
        if recuperacion and total < NOTA_APROBACION:
            errores[ide] = f"{nombre}: «aprobó con recuperación» exige una nota de 51 o más."
            continue
        nueva = {"literal": None, "notas": valores, "total": total, "recuperacion": recuperacion}
        antes = ({campo: f[campo] for campo, _, _ in DIMENSIONES}, f["tuvo_recuperacion"])
        if not ya_tenia or antes != (valores, recuperacion):
            cambios.append({"id_inscripcion": ide, **nueva})
    return cambios, errores


def guardar_notas(asignacion, id_periodo, cambios):
    """
    Guarda TODAS las notas cambiadas en UNA transacción.
    INSERT ... ON CONFLICT DO UPDATE ("upsert"): si el estudiante todavía no
    tenía nota en ese trimestre la crea; si ya tenía, la corrige. Así se usa la
    regla UNIQUE (id_inscripcion, id_asignacion, id_periodo) de tu tabla.
    """
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            # El trimestre debe seguir ABIERTO (FOR SHARE: nadie lo cierra mientras guardamos)
            cursor.execute("SELECT estado FROM periodo WHERE id_periodo = %s FOR SHARE", (id_periodo,))
            fila = cursor.fetchone()
            if fila is None or fila["estado"] != "Abierto":
                raise ValueError("El trimestre fue cerrado. No se guardó ninguna nota.")
            cursor.executemany(
                """
                INSERT INTO calificacion (id_inscripcion, id_asignacion, id_periodo,
                       nota_ser, nota_saber, nota_hacer, nota_decidir, nota_autoevaluacion,
                       nota_trimestral, valoracion_literal, tuvo_recuperacion)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id_inscripcion, id_asignacion, id_periodo) DO UPDATE SET
                    nota_ser = EXCLUDED.nota_ser, nota_saber = EXCLUDED.nota_saber,
                    nota_hacer = EXCLUDED.nota_hacer, nota_decidir = EXCLUDED.nota_decidir,
                    nota_autoevaluacion = EXCLUDED.nota_autoevaluacion,
                    nota_trimestral = EXCLUDED.nota_trimestral,
                    valoracion_literal = EXCLUDED.valoracion_literal,
                    tuvo_recuperacion = EXCLUDED.tuvo_recuperacion
                """,
                [(c["id_inscripcion"], asignacion["id_asignacion"], id_periodo,
                  *[c["notas"][campo] for campo, _, _ in DIMENSIONES],
                  c["total"], c["literal"], c["recuperacion"]) for c in cambios],
            )
    return len(cambios)


# ---------------------------------------------------------------------------
# RUTAS
# ---------------------------------------------------------------------------
@bp.route("/calificaciones/")
@rol_requerido("Direccion", "Docente")
def calificaciones():
    return render_template(
        "notas/calificaciones.html",
        asignaciones=mis_asignaciones(), periodo=periodo_por_defecto(),
    )


@bp.route("/calificaciones/<int:id_asignacion>", methods=["GET", "POST"])
@rol_requerido("Direccion", "Docente")
def planilla_notas(id_asignacion):
    asignacion = obtener_asignacion(id_asignacion)
    if asignacion is None:
        abort(404)    # no existe, o NO es una materia de este docente
    lista_periodos = periodos()
    pedido = request.values.get("periodo", "")
    periodo = next((p for p in lista_periodos if str(p["id_periodo"]) == pedido), None) or periodo_por_defecto()
    if periodo is None:
        abort(404)

    filas = planilla(asignacion, periodo["id_periodo"])
    errores, valores = {}, None
    if request.method == "POST":
        if periodo["estado"] != "Abierto":
            flash("Este trimestre está cerrado: no se puede modificar.", "error")
            return redirect(url_for("notas.planilla_notas", id_asignacion=id_asignacion, periodo=periodo["id_periodo"]))
        cambios, errores = calcular_notas(asignacion, filas, request.form)
        if not errores:
            try:
                cantidad = guardar_notas(asignacion, periodo["id_periodo"], cambios) if cambios else 0
            except ValueError as error:
                errores = {"general": str(error)}
            else:
                flash(f"{cantidad} nota(s) guardada(s)." if cantidad else "No había cambios que guardar.", "exito")
                return redirect(url_for("notas.planilla_notas", id_asignacion=id_asignacion, periodo=periodo["id_periodo"]))
        valores = request.form   # volver a mostrar lo que escribió

    return render_template(
        "notas/planilla.html",
        asignacion=asignacion, periodos=lista_periodos, periodo=periodo,
        filas=filas, errores=errores, valores=valores,
        dimensiones=DIMENSIONES, valoraciones=VALORACIONES_INICIAL,
        es_inicial=asignacion["nivel"] == "Inicial", aprobacion=NOTA_APROBACION,
    ), (400 if errores else 200)


# ---------------------------------------------------------------------------
# TRIMESTRES (Paso 9C) - solo Dirección: cerrar y reabrir (RN10)
# ---------------------------------------------------------------------------
def resumen_trimestres():
    """Cada trimestre de la gestión activa con cuántas notas y asistencias tiene."""
    return consultar_todos(
        f"""
        SELECT per.id_periodo, per.nombre, per.numero_periodo, per.fecha_inicio,
               per.fecha_fin, per.estado,
               (SELECT COUNT(*) FROM calificacion c WHERE c.id_periodo = per.id_periodo) AS notas,
               (SELECT COUNT(*) FROM asistencia a
                  JOIN asignacion_materia am ON am.id_asignacion = a.id_asignacion
                  JOIN paralelo p ON p.id_paralelo = am.id_paralelo
                 WHERE p.id_gestion = per.id_gestion
                   AND a.fecha BETWEEN per.fecha_inicio AND per.fecha_fin) AS asistencias
        FROM periodo per
        WHERE per.id_gestion = {GESTION_ACTIVA}
        ORDER BY per.numero_periodo
        """
    )


@bp.route("/trimestres/")
@rol_requerido("Direccion")
def trimestres():
    return render_template("notas/trimestres.html", trimestres=resumen_trimestres())


@bp.route("/trimestres/<int:id_periodo>/estado", methods=["POST"])
@rol_requerido("Direccion")
def cambiar_estado_trimestre(id_periodo):
    """
    UPDATE del estado. accion = "cerrar" (Abierto → Cerrado) o "abrir" (Cerrado → Abierto).
    El "AND estado = %s" hace que solo cambie si estaba en el estado esperado:
    si dos personas presionan a la vez, la segunda no cambia nada (rowcount = 0).
    """
    cambios = {"cerrar": ("Abierto", "Cerrado"), "abrir": ("Cerrado", "Abierto")}
    accion = request.form.get("accion")
    if accion not in cambios:
        abort(400)
    antes, despues = cambios[accion]
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                f"""UPDATE periodo SET estado = %s
                    WHERE id_periodo = %s AND estado = %s AND id_gestion = {GESTION_ACTIVA}
                    RETURNING nombre""",
                (despues, id_periodo, antes),
            )
            fila = cursor.fetchone()
    if fila is None:
        flash("No se cambió nada: el trimestre no existe o ya estaba en ese estado.", "error")
    elif despues == "Cerrado":
        flash(f"{fila['nombre']} cerrado: sus notas y asistencias quedan de solo lectura.", "exito")
    else:
        flash(f"{fila['nombre']} reabierto: los docentes ya pueden registrar y corregir.", "exito")
    return redirect(url_for("notas.trimestres"))


# ---------------------------------------------------------------------------
# ASISTENCIA (Paso 9B) - por materia y por fecha
# Reglas: la fecha debe caer dentro de un trimestre ABIERTO y no ser futura.
#         RN11: 3 atrasos = 1 falta. Nunca se borra: solo se registra o corrige.
# ---------------------------------------------------------------------------
ESTADOS_ASISTENCIA = ["Presente", "Falta", "Atraso", "Licencia"]


def periodo_de_fecha(fecha):
    """El trimestre que contiene esa fecha (o None si cae en vacaciones)."""
    return next((p for p in periodos() if p["fecha_inicio"] <= fecha <= p["fecha_fin"]), None)


def fecha_por_defecto():
    """Hoy si cae en un trimestre abierto; si no, el último día del último trimestre abierto;
    si no hay ninguno abierto, hoy (solo para mirar)."""
    hoy = hoy_bolivia()
    actual = periodo_de_fecha(hoy)
    if actual and actual["estado"] == "Abierto":
        return hoy
    abiertos = [p for p in periodos() if p["estado"] == "Abierto" and p["fecha_inicio"] <= hoy]
    return min(abiertos[-1]["fecha_fin"], hoy) if abiertos else hoy


def lista_asistencia(asignacion, fecha):
    """Estudiantes del curso para esa fecha con lo que ya se registró (si hay algo)."""
    filas = consultar_todos(
        """
        SELECT i.id_inscripcion, e.nombre_completo, i.estado, i.fecha_inscripcion,
               a.id_asistencia, a.estado AS asistencia, a.observacion
        FROM inscripcion i
        JOIN estudiante e ON e.id_estudiante = i.id_estudiante
        LEFT JOIN asistencia a ON a.id_inscripcion = i.id_inscripcion
                              AND a.id_asignacion = %s AND a.fecha = %s
        WHERE i.id_paralelo = %s
          AND ((i.estado = ANY(%s) AND i.fecha_inscripcion <= %s) OR a.id_asistencia IS NOT NULL)
        ORDER BY e.nombre_completo
        """,
        (asignacion["id_asignacion"], fecha, asignacion["id_paralelo"], list(EN_CURSO), fecha),
    )
    for f in filas:
        f["editable"] = f["estado"] in EN_CURSO and f["fecha_inscripcion"] <= fecha
    return filas


def resumen_asistencia(asignacion, desde, hasta):
    """Totales por estudiante entre dos fechas (RN11: faltas + atrasos ÷ 3, división entera)."""
    return consultar_todos(
        """
        SELECT e.nombre_completo,
               COUNT(*) FILTER (WHERE a.estado = 'Presente') AS presentes,
               COUNT(*) FILTER (WHERE a.estado = 'Falta')    AS faltas,
               COUNT(*) FILTER (WHERE a.estado = 'Atraso')   AS atrasos,
               COUNT(*) FILTER (WHERE a.estado = 'Licencia') AS licencias,
               COUNT(*) FILTER (WHERE a.estado = 'Falta')
                 + COUNT(*) FILTER (WHERE a.estado = 'Atraso') / 3 AS faltas_computadas
        FROM asistencia a
        JOIN inscripcion i ON i.id_inscripcion = a.id_inscripcion
        JOIN estudiante e  ON e.id_estudiante = i.id_estudiante
        WHERE a.id_asignacion = %s AND a.fecha BETWEEN %s AND %s
        GROUP BY e.nombre_completo
        ORDER BY e.nombre_completo
        """,
        (asignacion["id_asignacion"], desde, hasta),
    )


def fechas_registradas(asignacion, desde, hasta):
    return [f["fecha"] for f in consultar_todos(
        """SELECT DISTINCT fecha FROM asistencia
           WHERE id_asignacion = %s AND fecha BETWEEN %s AND %s ORDER BY fecha DESC""",
        (asignacion["id_asignacion"], desde, hasta),
    )]


def motivo_bloqueo(fecha, periodo):
    """Por qué NO se puede registrar en esa fecha (None = sí se puede)."""
    if fecha > hoy_bolivia():
        return "No se puede registrar asistencia de una fecha futura."
    if periodo is None:
        return "Esa fecha no pertenece a ningún trimestre (vacaciones o fuera de la gestión)."
    if periodo["estado"] != "Abierto":
        return f"El {periodo['nombre']} está cerrado (RN10): la asistencia es de solo lectura."
    return None


def calcular_asistencia(filas, formulario):
    """Devuelve (cambios, errores). Solo entran las filas nuevas o modificadas."""
    cambios, errores = [], {}
    for f in filas:
        if not f["editable"]:
            continue
        ide = f["id_inscripcion"]
        estado = formulario.get(f"estado_{ide}", "")
        observacion = " ".join(formulario.get(f"obs_{ide}", "").split()) or None
        if estado not in ESTADOS_ASISTENCIA:
            errores[ide] = f"{f['nombre_completo']}: elige Presente, Falta, Atraso o Licencia."
            continue
        if observacion and len(observacion) > 150:
            errores[ide] = f"{f['nombre_completo']}: la observación puede tener hasta 150 caracteres."
            continue
        if f["id_asistencia"] is None or (estado, observacion) != (f["asistencia"], f["observacion"]):
            cambios.append({"id_inscripcion": ide, "estado": estado, "observacion": observacion})
    return cambios, errores


def guardar_asistencia(asignacion, fecha, id_periodo, cambios):
    """Upsert de toda la lista en UNA transacción, comprobando que el trimestre siga abierto."""
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                "SELECT estado, fecha_inicio, fecha_fin FROM periodo WHERE id_periodo = %s FOR SHARE",
                (id_periodo,),
            )
            p = cursor.fetchone()
            if p is None or p["estado"] != "Abierto" or not p["fecha_inicio"] <= fecha <= p["fecha_fin"]:
                raise ValueError("El trimestre fue cerrado. No se guardó la asistencia.")
            cursor.executemany(
                """
                INSERT INTO asistencia (id_inscripcion, id_asignacion, fecha, estado, observacion)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (id_inscripcion, id_asignacion, fecha) DO UPDATE SET
                    estado = EXCLUDED.estado, observacion = EXCLUDED.observacion
                """,
                [(c["id_inscripcion"], asignacion["id_asignacion"], fecha, c["estado"], c["observacion"])
                 for c in cambios],
            )
    return len(cambios)


@bp.route("/asistencia/")
@rol_requerido("Direccion", "Docente")
def asistencia():
    asignaciones = mis_asignaciones()   # ya trae "clases" (días con asistencia)
    return render_template("notas/asistencia_materias.html", asignaciones=asignaciones,
                           fecha=fecha_por_defecto())


@bp.route("/asistencia/<int:id_asignacion>", methods=["GET", "POST"])
@rol_requerido("Direccion", "Docente")
def lista_de_asistencia(id_asignacion):
    asignacion = obtener_asignacion(id_asignacion)
    if asignacion is None:
        abort(404)    # no existe, o NO es una materia de este docente
    try:
        fecha = date.fromisoformat(request.values.get("fecha", ""))
    except ValueError:
        fecha = fecha_por_defecto()
    periodo = periodo_de_fecha(fecha)
    bloqueo = motivo_bloqueo(fecha, periodo)
    filas = lista_asistencia(asignacion, fecha)
    errores, valores = {}, None
    volver = redirect(url_for("notas.lista_de_asistencia", id_asignacion=id_asignacion, fecha=fecha.isoformat()))

    if request.method == "POST":
        if bloqueo:
            flash(bloqueo, "error")
            return volver
        cambios, errores = calcular_asistencia(filas, request.form)
        if not errores:
            try:
                cantidad = guardar_asistencia(asignacion, fecha, periodo["id_periodo"], cambios) if cambios else 0
            except ValueError as error:
                errores = {"general": str(error)}
            else:
                flash(f"Asistencia del {fecha.strftime('%d/%m/%Y')} guardada ({cantidad} registro(s))."
                      if cantidad else "No había cambios que guardar.", "exito")
                return volver
        valores = request.form

    return render_template(
        "notas/asistencia.html",
        asignacion=asignacion, fecha=fecha, periodo=periodo, bloqueo=bloqueo,
        filas=filas, errores=errores, valores=valores, estados=ESTADOS_ASISTENCIA,
        hoy=hoy_bolivia(), fin_de_semana=fecha.weekday() >= 5,
        fechas=fechas_registradas(asignacion, periodo["fecha_inicio"], periodo["fecha_fin"]) if periodo else [],
        resumen=resumen_asistencia(asignacion, periodo["fecha_inicio"], periodo["fecha_fin"]) if periodo else [],
    ), (400 if errores else 200)
