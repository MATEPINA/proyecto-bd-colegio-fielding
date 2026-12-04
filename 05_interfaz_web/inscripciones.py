"""
inscripciones.py - Módulo de Inscripciones (Blueprint)

Paso 6A: LISTA de inscripciones de la gestión activa + CUPOS por curso.
         Solo LEE la base de datos.

Paso 6B: NUEVA inscripción → INSERT en inscripcion + sus cuotas (cargo_estudiante),
         todo en UNA transacción. Antes de guardar se muestra una REVISIÓN.

Paso 6C: RETIRO → UPDATE de inscripcion (estado 'Retirado' + fecha) y las cuotas
         que vencen DESPUÉS del retiro pasan a 'No_Exigible' (RN05). También
         con revisión previa y en UNA transacción.

Reglas del negocio acordadas (de tus scripts SQL):
  RN03: descuento por hermano automático → 1.º 0 %, 2.º 10 %, 3.º en adelante 50 %
  RN05: al retirar, solo las cuotas que vencen DESPUÉS del retiro dejan de cobrarse

Quién puede entrar: Dirección y Secretaría/Caja.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from math import ceil

import psycopg
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from auth import rol_requerido
from db import consultar_todos, consultar_uno, hoy_bolivia, obtener_conexion
# Reutilizamos lo que ya existe en estudiantes.py (no lo copiamos dos veces)
from estudiantes import GESTION_ACTIVA, MESES, _numero_o_none, _escapar_like

bp = Blueprint("inscripciones", __name__, url_prefix="/inscripciones")

POR_PAGINA = 15
ESTADOS = ["Activo", "Oyente", "Retirado", "Concluido"]
# Estados que ocupan un lugar en el curso (un retirado deja su cupo libre)
OCUPAN_CUPO = ("Activo", "Oyente")


def cursos_con_cupo():
    """Cada curso (paralelo) de la gestión activa con sus lugares ocupados."""
    return consultar_todos(
        f"""
        SELECT p.id_paralelo, n.nombre AS nivel, g.nombre || ' ' || p.letra AS curso,
               p.cupo_maximo,
               COUNT(i.id_inscripcion) FILTER (WHERE i.estado = ANY(%s)) AS ocupados
        FROM paralelo p
        JOIN grado g ON g.id_grado = p.id_grado
        JOIN nivel n ON n.id_nivel = g.id_nivel
        LEFT JOIN inscripcion i ON i.id_paralelo = p.id_paralelo
        WHERE p.id_gestion = {GESTION_ACTIVA}
        GROUP BY p.id_paralelo, n.id_nivel, n.nombre, g.numero_orden, g.nombre, p.letra, p.cupo_maximo
        ORDER BY n.id_nivel, g.numero_orden, p.letra
        """,
        (list(OCUPAN_CUPO),),   # = ANY(lista): "el estado es alguno de la lista"
    )


def leer_filtros():
    estado = request.args.get("estado", "")
    return {
        "q": request.args.get("q", "").strip()[:60],
        "curso": _numero_o_none(request.args.get("curso")),
        "estado": estado if estado in ESTADOS else "",
        "pagina": max(_numero_o_none(request.args.get("pagina")) or 1, 1),
    }


def buscar_inscripciones(filtros):
    condiciones = [f"i.id_gestion = {GESTION_ACTIVA}"]
    parametros = []
    if filtros["q"]:
        condiciones.append("e.nombre_completo ILIKE %s")
        parametros.append(f"%{_escapar_like(filtros['q'])}%")
    if filtros["curso"]:
        condiciones.append("i.id_paralelo = %s")
        parametros.append(filtros["curso"])
    if filtros["estado"]:
        condiciones.append("i.estado = %s")
        parametros.append(filtros["estado"])

    desde = f"""
        FROM inscripcion i
        JOIN estudiante e ON e.id_estudiante = i.id_estudiante
        JOIN paralelo p   ON p.id_paralelo = i.id_paralelo
        JOIN grado g      ON g.id_grado = p.id_grado
        JOIN nivel n      ON n.id_nivel = g.id_nivel
        WHERE {" AND ".join(condiciones)}
    """
    total = consultar_uno(f"SELECT COUNT(*) AS total {desde}", parametros)["total"]
    paginas = max(ceil(total / POR_PAGINA), 1)
    pagina = min(filtros["pagina"], paginas)

    inscripciones = consultar_todos(
        f"""
        SELECT i.id_inscripcion, e.id_estudiante, e.nombre_completo,
               n.nombre AS nivel, g.nombre || ' ' || p.letra AS curso,
               i.fecha_inscripcion, i.mes_inicio, i.orden_hermano,
               i.porcentaje_descuento, i.estado, i.fecha_retiro,
               (SELECT COUNT(*) FROM cargo_estudiante c
                 WHERE c.id_inscripcion = i.id_inscripcion) AS cuotas
        {desde}
        ORDER BY n.id_nivel, g.numero_orden, e.nombre_completo
        LIMIT %s OFFSET %s
        """,
        parametros + [POR_PAGINA, (pagina - 1) * POR_PAGINA],
    )
    return {"inscripciones": inscripciones, "total": total,
            "pagina": pagina, "paginas": paginas, "por_pagina": POR_PAGINA}


def resumen():
    """Números para las tarjetas de arriba."""
    return consultar_uno(
        f"""
        SELECT COUNT(*) FILTER (WHERE estado = 'Activo')   AS activos,
               COUNT(*) FILTER (WHERE estado = 'Oyente')   AS oyentes,
               COUNT(*) FILTER (WHERE estado = 'Retirado') AS retirados,
               COUNT(*) FILTER (WHERE NOT EXISTS (
                   SELECT 1 FROM cargo_estudiante c
                   WHERE c.id_inscripcion = inscripcion.id_inscripcion)) AS sin_cuotas
        FROM inscripcion
        WHERE id_gestion = {GESTION_ACTIVA}
        """
    )


@bp.route("/")
@rol_requerido("Direccion", "Secretaria_Caja")
def lista():
    filtros = leer_filtros()
    return render_template(
        "inscripciones/lista.html",
        resultado=buscar_inscripciones(filtros),
        filtros=filtros,
        cursos=cursos_con_cupo(),
        resumen=resumen(),
        estados=ESTADOS,
        meses=MESES,
    )


# ---------------------------------------------------------------------------
# NUEVA INSCRIPCIÓN (Paso 6B) - ESTO SÍ ESCRIBE EN LA BD
# ---------------------------------------------------------------------------
ESTADOS_AL_INSCRIBIR = ["Activo", "Oyente"]


def descuento_por_hermano(orden):
    """RN03: 1.er hijo 0 %, 2.º hijo 10 %, 3.º en adelante 50 %."""
    if orden >= 3:
        return Decimal("50")
    if orden == 2:
        return Decimal("10")
    return Decimal("0")


def _centavos(monto):
    """Redondea a 2 decimales como en caja: 31.605 → 31.61"""
    return monto.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def estudiantes_sin_inscripcion():
    """Estudiantes que todavía NO están inscritos en la gestión activa."""
    return consultar_todos(
        f"""
        SELECT e.id_estudiante, e.nombre_completo, t.nombre_completo AS tutor
        FROM estudiante e
        JOIN tutor t ON t.id_tutor = e.id_tutor
        WHERE NOT EXISTS (SELECT 1 FROM inscripcion i
                          WHERE i.id_estudiante = e.id_estudiante
                            AND i.id_gestion = {GESTION_ACTIVA})
        ORDER BY e.nombre_completo
        """
    )


def calcular_inscripcion(formulario):
    """
    Revisa el formulario y CALCULA todo lo que se guardaría (sin guardar nada):
    orden de hermano, descuento y la lista de cuotas.
    Devuelve (plan, errores). Se usa tanto para "Revisar" como para "Confirmar":
    al confirmar se vuelve a calcular TODO en el servidor (nunca confiamos en
    valores escondidos que podrían haber sido modificados en el navegador).
    """
    errores = {}
    gestion = consultar_uno(
        f"SELECT id_gestion, anio, dia_vencimiento FROM gestion WHERE id_gestion = {GESTION_ACTIVA}"
    )
    if gestion is None:
        return None, {"general": "No hay una gestión activa."}

    # --- Estudiante: debe existir y no estar inscrito en esta gestión ---
    id_estudiante = _numero_o_none(formulario.get("id_estudiante"))
    estudiante = id_estudiante and consultar_uno(
        """
        SELECT e.id_estudiante, e.nombre_completo, e.id_tutor,
               EXISTS (SELECT 1 FROM inscripcion i
                       WHERE i.id_estudiante = e.id_estudiante AND i.id_gestion = %s) AS ya_inscrito
        FROM estudiante e WHERE e.id_estudiante = %s
        """,
        (gestion["id_gestion"], id_estudiante),
    )
    if not estudiante:
        errores["id_estudiante"] = "Elige un estudiante de la lista."
    elif estudiante["ya_inscrito"]:
        errores["id_estudiante"] = f"Ya está inscrito en la gestión {gestion['anio']}."

    # --- Curso: debe ser de esta gestión y tener cupo ---
    id_paralelo = _numero_o_none(formulario.get("id_paralelo"))
    curso = next((c for c in cursos_con_cupo() if c["id_paralelo"] == id_paralelo), None)
    if curso is None:
        errores["id_paralelo"] = "Elige un curso de la lista."
    elif curso["ocupados"] >= curso["cupo_maximo"]:
        errores["id_paralelo"] = f"El curso está lleno ({curso['ocupados']} de {curso['cupo_maximo']})."

    # --- Fecha, mes de inicio y estado ---
    try:
        fecha = date.fromisoformat(formulario.get("fecha_inscripcion", ""))
    except ValueError:
        fecha = None
        errores["fecha_inscripcion"] = "La fecha no es válida."
    if fecha and fecha > hoy_bolivia():
        errores["fecha_inscripcion"] = "La fecha no puede ser futura."
    elif fecha and fecha.year < gestion["anio"] - 1:
        errores["fecha_inscripcion"] = f"La fecha no corresponde a la gestión {gestion['anio']}."

    mes_inicio = _numero_o_none(formulario.get("mes_inicio"))
    if mes_inicio not in MESES:
        errores["mes_inicio"] = "Elige un mes entre febrero y noviembre."

    estado = formulario.get("estado", "Activo")
    if estado not in ESTADOS_AL_INSCRIBIR:
        errores["estado"] = "Elige Activo u Oyente."

    if errores:
        return None, errores

    # --- Tarifa del nivel del curso para esta gestión ---
    tarifa = consultar_uno(
        """
        SELECT t.costo_matricula, t.costo_mensualidad
        FROM tarifa_nivel t
        JOIN grado g    ON g.id_nivel = t.id_nivel
        JOIN paralelo p ON p.id_grado = g.id_grado
        WHERE p.id_paralelo = %s AND t.id_gestion = %s
        """,
        (id_paralelo, gestion["id_gestion"]),
    )
    if tarifa is None:
        return None, {"general": f"No hay tarifa registrada para el nivel {curso['nivel']} en {gestion['anio']}."}

    conceptos = {c["tipo_concepto"]: c for c in consultar_todos(
        "SELECT id_concepto, nombre, tipo_concepto FROM concepto_cobro WHERE tipo_concepto = ANY(%s)",
        (["Matricula", "Mensualidad"],),
    )}
    if len(conceptos) < 2:
        return None, {"general": "Faltan los conceptos de cobro 'Matricula' o 'Mensualidad'."}

    # --- RN03: orden de hermano = hermanos ya inscritos (mismo tutor) + 1 ---
    hermanos = consultar_uno(
        """
        SELECT COUNT(*) AS cantidad
        FROM inscripcion i
        JOIN estudiante e ON e.id_estudiante = i.id_estudiante
        WHERE e.id_tutor = %s AND e.id_estudiante <> %s
          AND i.id_gestion = %s AND i.estado = ANY(%s)
        """,
        (estudiante["id_tutor"], id_estudiante, gestion["id_gestion"], list(OCUPAN_CUPO)),
    )["cantidad"]
    orden = hermanos + 1
    porcentaje = descuento_por_hermano(orden)

    # --- Las cuotas que se crearán ---
    dia = gestion["dia_vencimiento"]
    cuotas = []
    # Matrícula: sin descuento; vence el día de cobro del mes de inicio
    # (o el día de la inscripción, si se inscribió después de esa fecha).
    vence_matricula = max(date(gestion["anio"], mes_inicio, dia), fecha)
    cuotas.append({
        "id_concepto": conceptos["Matricula"]["id_concepto"], "concepto": conceptos["Matricula"]["nombre"],
        "mes_numero": None, "fecha_vencimiento": vence_matricula,
        "monto_base": tarifa["costo_matricula"], "descuento_hermano": Decimal("0.00"),
        "monto_final": tarifa["costo_matricula"],
    })
    # Mensualidades: desde el mes de inicio hasta noviembre, con descuento de hermano
    for mes in range(mes_inicio, 12):
        base = tarifa["costo_mensualidad"]
        descuento = _centavos(base * porcentaje / 100)
        cuotas.append({
            "id_concepto": conceptos["Mensualidad"]["id_concepto"], "concepto": conceptos["Mensualidad"]["nombre"],
            "mes_numero": mes, "fecha_vencimiento": date(gestion["anio"], mes, dia),
            "monto_base": base, "descuento_hermano": descuento, "monto_final": base - descuento,
        })

    plan = {
        "gestion": gestion, "estudiante": estudiante, "curso": curso,
        "fecha": fecha, "mes_inicio": mes_inicio, "estado": estado,
        "orden_hermano": orden, "porcentaje": porcentaje,
        "cuotas": cuotas, "total": sum(c["monto_final"] for c in cuotas),
    }
    return plan, {}


def guardar_inscripcion(plan):
    """
    Guarda la inscripción y TODAS sus cuotas en una sola transacción.
    Si algo falla (curso lleno, estudiante ya inscrito...), no queda nada guardado.
    """
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            # FOR UPDATE "bloquea" el curso mientras guardamos: si dos personas
            # inscriben a la vez en el último lugar, la segunda espera y luego
            # ve que ya no hay cupo. Así nunca se pasa del cupo máximo.
            cursor.execute(
                "SELECT cupo_maximo FROM paralelo WHERE id_paralelo = %s FOR UPDATE",
                (plan["curso"]["id_paralelo"],),
            )
            cupo = cursor.fetchone()["cupo_maximo"]
            cursor.execute(
                "SELECT COUNT(*) AS ocupados FROM inscripcion WHERE id_paralelo = %s AND estado = ANY(%s)",
                (plan["curso"]["id_paralelo"], list(OCUPAN_CUPO)),
            )
            if cursor.fetchone()["ocupados"] >= cupo:
                raise ValueError("El curso se llenó mientras completabas el formulario.")

            cursor.execute(
                """
                INSERT INTO inscripcion (id_estudiante, id_paralelo, id_gestion, fecha_inscripcion,
                                         mes_inicio, orden_hermano, porcentaje_descuento, estado)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id_inscripcion
                """,
                (plan["estudiante"]["id_estudiante"], plan["curso"]["id_paralelo"],
                 plan["gestion"]["id_gestion"], plan["fecha"], plan["mes_inicio"],
                 plan["orden_hermano"], plan["porcentaje"], plan["estado"]),
            )
            id_inscripcion = cursor.fetchone()["id_inscripcion"]

            # executemany: el mismo INSERT, una vez por cada cuota
            cursor.executemany(
                """
                INSERT INTO cargo_estudiante (id_inscripcion, id_concepto, mes_numero, fecha_vencimiento,
                                              monto_base, descuento_hermano, descuento_anticipado,
                                              monto_final, saldo_pendiente, estado)
                VALUES (%s, %s, %s, %s, %s, %s, 0, %s, %s, 'Pendiente')
                """,
                [(id_inscripcion, c["id_concepto"], c["mes_numero"], c["fecha_vencimiento"],
                  c["monto_base"], c["descuento_hermano"], c["monto_final"], c["monto_final"])
                 for c in plan["cuotas"]],
            )
    return id_inscripcion


def _valores_iniciales():
    """Valores por defecto del formulario: hoy y el mes actual (entre feb. y nov.)."""
    hoy = hoy_bolivia()
    return {
        "id_estudiante": request.args.get("estudiante", ""),
        "fecha_inscripcion": hoy.isoformat(),
        "mes_inicio": str(min(max(hoy.month, 2), 11)),
        "estado": "Activo",
    }


@bp.route("/nueva", methods=["GET", "POST"])
@rol_requerido("Direccion", "Secretaria_Caja")
def nueva():
    valores, errores, plan = _valores_iniciales(), {}, None

    if request.method == "POST":
        valores = request.form
        plan, errores = calcular_inscripcion(request.form)
        accion = request.form.get("accion")

        if plan and accion == "confirmar":
            try:
                guardar_inscripcion(plan)
            except ValueError as error:                 # curso lleno a último momento
                errores, plan = {"general": str(error)}, None
            except psycopg.errors.UniqueViolation:      # alguien lo inscribió a la vez
                errores, plan = {"general": "Este estudiante ya fue inscrito en esta gestión."}, None
            else:
                flash(f"Inscripción registrada con {len(plan['cuotas'])} cuotas generadas.", "exito")
                return redirect(url_for("estudiantes.ficha", id_estudiante=plan["estudiante"]["id_estudiante"]))
        elif accion == "corregir":
            plan = None   # volver al formulario con los mismos datos

    return render_template(
        "inscripciones/nueva.html",
        valores=valores, errores=errores, plan=plan,
        estudiantes=estudiantes_sin_inscripcion(), cursos=cursos_con_cupo(),
        meses=MESES, estados=ESTADOS_AL_INSCRIBIR,
    ), (400 if errores else 200)


# ---------------------------------------------------------------------------
# RETIRO (Paso 6C) - ESTO SÍ ESCRIBE EN LA BD
# ---------------------------------------------------------------------------
# Cuotas que todavía se deben y que el retiro puede "congelar"
CONGELABLES = ["Pendiente", "Parcial", "Atrasado"]


def datos_inscripcion(id_inscripcion):
    return consultar_uno(
        """
        SELECT i.id_inscripcion, i.estado, i.fecha_inscripcion, i.fecha_retiro,
               e.id_estudiante, e.nombre_completo,
               g.nombre || ' ' || p.letra AS curso, ge.anio AS gestion
        FROM inscripcion i
        JOIN estudiante e ON e.id_estudiante = i.id_estudiante
        JOIN paralelo p   ON p.id_paralelo = i.id_paralelo
        JOIN grado g      ON g.id_grado = p.id_grado
        JOIN gestion ge   ON ge.id_gestion = i.id_gestion
        WHERE i.id_inscripcion = %s
        """,
        (id_inscripcion,),
    )


def calcular_retiro(inscripcion, formulario):
    """
    Valida la fecha y calcula qué pasará con cada cuota (sin guardar nada).
    RN05: solo las cuotas que vencen DESPUÉS de la fecha de retiro y que aún
    se deben pasan a 'No_Exigible'. Las que vencieron antes se siguen cobrando.
    """
    try:
        fecha = date.fromisoformat(formulario.get("fecha_retiro", ""))
    except ValueError:
        return None, {"fecha_retiro": "La fecha no es válida."}
    if fecha > hoy_bolivia():
        return None, {"fecha_retiro": "La fecha de retiro no puede ser futura."}
    if fecha < inscripcion["fecha_inscripcion"]:
        return None, {"fecha_retiro": "El retiro no puede ser antes de la fecha de inscripción "
                                      f"({inscripcion['fecha_inscripcion'].strftime('%d/%m/%Y')})."}

    cuotas = consultar_todos(
        """
        SELECT c.id_cargo, cc.nombre AS concepto, c.mes_numero, c.fecha_vencimiento,
               c.monto_final, c.saldo_pendiente, c.estado
        FROM cargo_estudiante c
        JOIN concepto_cobro cc ON cc.id_concepto = c.id_concepto
        WHERE c.id_inscripcion = %s
        ORDER BY c.fecha_vencimiento, cc.tipo_concepto
        """,
        (inscripcion["id_inscripcion"],),
    )
    for c in cuotas:
        se_congela = c["estado"] in CONGELABLES and c["fecha_vencimiento"] > fecha
        c["nuevo_estado"] = "No_Exigible" if se_congela else c["estado"]

    congeladas = [c for c in cuotas if c["nuevo_estado"] != c["estado"]]
    siguen = [c for c in cuotas if c["estado"] in CONGELABLES and c["nuevo_estado"] == c["estado"]]
    return {
        "fecha": fecha,
        "cuotas": cuotas,
        "congeladas": len(congeladas),
        "monto_congelado": sum(c["saldo_pendiente"] for c in congeladas),
        "monto_que_sigue": sum(c["saldo_pendiente"] for c in siguen),
    }, {}


def guardar_retiro(id_inscripcion, fecha):
    """Retira y congela cuotas en UNA transacción. Devuelve cuántas cuotas se congelaron."""
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            # Bloqueamos la inscripción y revisamos que siga activa (por si
            # otra persona la retiró mientras tanto).
            cursor.execute(
                "SELECT estado FROM inscripcion WHERE id_inscripcion = %s FOR UPDATE",
                (id_inscripcion,),
            )
            fila = cursor.fetchone()
            if fila is None or fila["estado"] not in OCUPAN_CUPO:
                raise ValueError("Esta inscripción ya no está activa.")

            cursor.execute(
                "UPDATE inscripcion SET estado = 'Retirado', fecha_retiro = %s WHERE id_inscripcion = %s",
                (fecha, id_inscripcion),
            )
            cursor.execute(
                """
                UPDATE cargo_estudiante
                SET estado = 'No_Exigible'
                WHERE id_inscripcion = %s
                  AND estado = ANY(%s)
                  AND fecha_vencimiento > %s
                """,
                (id_inscripcion, CONGELABLES, fecha),
            )
            return cursor.rowcount   # cuántas cuotas cambió el UPDATE


@bp.route("/<int:id_inscripcion>/retirar", methods=["GET", "POST"])
@rol_requerido("Direccion", "Secretaria_Caja")
def retirar(id_inscripcion):
    inscripcion = datos_inscripcion(id_inscripcion)
    if inscripcion is None:
        abort(404)
    if inscripcion["estado"] not in OCUPAN_CUPO:
        flash(f"Esta inscripción ya está en estado «{inscripcion['estado']}»; no se puede retirar.", "error")
        return redirect(url_for("estudiantes.ficha", id_estudiante=inscripcion["id_estudiante"]))

    valores, errores, plan = {"fecha_retiro": hoy_bolivia().isoformat()}, {}, None
    if request.method == "POST":
        valores = request.form
        plan, errores = calcular_retiro(inscripcion, request.form)
        accion = request.form.get("accion")
        if plan and accion == "confirmar":
            try:
                congeladas = guardar_retiro(id_inscripcion, plan["fecha"])
            except ValueError as error:
                errores, plan = {"general": str(error)}, None
            else:
                flash(f"Estudiante retirado. {congeladas} cuota(s) pasaron a «No exigible».", "exito")
                return redirect(url_for("estudiantes.ficha", id_estudiante=inscripcion["id_estudiante"]))
        elif accion == "corregir":
            plan = None

    return render_template(
        "inscripciones/retirar.html",
        inscripcion=inscripcion, valores=valores, errores=errores, plan=plan, meses=MESES,
    ), (400 if errores else 200)
