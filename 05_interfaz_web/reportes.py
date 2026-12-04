"""
reportes.py - Paso 10: REPORTES (solo lectura)
================================================
Muestra las 3 VISTAS que creamos en 06_operaciones_vistas.sql:

    vw_estado_cuenta_estudiantes   → /reportes/estado-cuenta  (deudas por estudiante)
    vw_boletin_trimestral          → /reportes/boletin        (notas por estudiante)
    vw_resumen_asistencia_materia  → /reportes/asistencia     (faltas por materia, RN11)

Una VISTA es una consulta guardada en PostgreSQL con nombre: aquí la leemos
como si fuera una tabla (SELECT ... FROM vw_...). Este archivo NUNCA escribe.

Cada página acepta ?formato=csv para descargar la misma tabla (con los mismos
filtros) en un archivo que Excel abre directamente.

Lo pueden ver Dirección y Secretaría/Caja.
"""

import csv
import io
from decimal import Decimal

from flask import Blueprint, Response, render_template, request

from academico import sin_tildes
from auth import rol_requerido
from db import consultar_todos, hoy_bolivia
from estudiantes import GESTION_ACTIVA, _escapar_like

bp = Blueprint("reportes", __name__, url_prefix="/reportes")
ROLES = ("Direccion", "Secretaria_Caja")
ESTADOS_INSCRIPCION = ["Activo", "Oyente", "Retirado"]


# ---------------------------------------------------------------------------
# Ayudantes comunes
# ---------------------------------------------------------------------------
def _filtro_texto(columnas, q, condiciones, parametros):
    """Agrega 'alguna de estas columnas contiene q' (sin importar tildes ni mayúsculas)."""
    if q:
        patron = f"%{_escapar_like(q.lower())}%"
        partes = [f"{sin_tildes(c)} LIKE {sin_tildes('%s')}" for c in columnas]
        condiciones.append("(" + " OR ".join(partes) + ")")
        parametros.extend([patron] * len(columnas))


def _where(condiciones):
    return ("WHERE " + " AND ".join(condiciones)) if condiciones else ""


def opciones_cursos():
    """Todos los cursos en orden (Inicial → Primaria → Secundaria) para los filtros."""
    return consultar_todos(
        """SELECT n.nombre AS nivel, g.nombre AS curso
           FROM grado g JOIN nivel n ON n.id_nivel = g.id_nivel
           ORDER BY n.id_nivel, g.numero_orden"""
    )


def opciones_trimestres():
    return consultar_todos(
        # GESTION_ACTIVA es SQL fijo (una subconsulta), no un dato del usuario: va dentro del texto
        f"SELECT nombre, estado FROM periodo WHERE id_gestion = {GESTION_ACTIVA} ORDER BY numero_periodo"
    )


def _celda(valor):
    """Prepara un valor para el CSV: coma decimal y protección contra fórmulas."""
    if valor is None:
        return ""
    if isinstance(valor, Decimal):
        return f"{valor:.2f}".replace(".", ",")
    texto = str(valor)
    if texto[:1] in ("=", "+", "-", "@"):   # Excel lo tomaría como fórmula
        texto = "'" + texto
    return texto


def descargar_csv(nombre, columnas, filas):
    """columnas = [(clave, título), ...]. Devuelve el archivo para descargar."""
    salida = io.StringIO()
    escritor = csv.writer(salida, delimiter=";")
    escritor.writerow([titulo for _, titulo in columnas])
    for fila in filas:
        escritor.writerow([_celda(fila[clave]) for clave, _ in columnas])
    archivo = f"{nombre}_{hoy_bolivia().isoformat()}.csv"
    return Response(
        "﻿" + salida.getvalue(),   # el BOM hace que Excel lea bien las tildes
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{archivo}"'},
    )


def quiere_csv():
    return request.args.get("formato") == "csv"


# ---------------------------------------------------------------------------
# Portada
# ---------------------------------------------------------------------------
@bp.route("/")
@rol_requerido(*ROLES)
def inicio():
    totales = consultar_todos(
        """SELECT (SELECT COALESCE(SUM(saldo_pendiente_bs), 0) FROM vw_estado_cuenta_estudiantes) AS saldo,
                  (SELECT COUNT(*) FROM vw_estado_cuenta_estudiantes WHERE saldo_pendiente_bs > 0) AS con_deuda,
                  (SELECT COUNT(DISTINCT estudiante) FROM vw_boletin_trimestral) AS con_notas,
                  (SELECT COUNT(*) FROM vw_resumen_asistencia_materia WHERE faltas_totales_computadas > 0) AS con_faltas"""
    )[0]
    return render_template("reportes/inicio.html", t=totales)


# ---------------------------------------------------------------------------
# 1) ESTADO DE CUENTA
# ---------------------------------------------------------------------------
COLUMNAS_CUENTA = [
    ("estudiante", "Estudiante"), ("nivel", "Nivel"), ("curso", "Curso"), ("tutor", "Tutor"),
    ("telefono_tutor", "Teléfono"), ("estado_inscripcion", "Inscripción"),
    ("total_exigible_bs", "Exigible (Bs)"), ("total_pagado_bs", "Pagado (Bs)"),
    ("saldo_pendiente_bs", "Saldo (Bs)"),
]


def leer_filtros_cuenta():
    a = request.args
    return {
        "q": " ".join(a.get("q", "").split())[:60],
        "curso": a.get("curso", ""),
        "estado": a.get("estado", "") if a.get("estado") in ESTADOS_INSCRIPCION else "",
        "deuda": a.get("deuda") == "1",
    }


def estado_de_cuenta(f):
    condiciones, parametros = [], []
    _filtro_texto(["estudiante", "tutor"], f["q"], condiciones, parametros)
    if f["curso"]:
        condiciones.append("curso = %s"); parametros.append(f["curso"])
    if f["estado"]:
        condiciones.append("estado_inscripcion = %s"); parametros.append(f["estado"])
    if f["deuda"]:
        condiciones.append("saldo_pendiente_bs > 0")
    return consultar_todos(
        f"""SELECT v.*, i.id_estudiante
            FROM vw_estado_cuenta_estudiantes v
            JOIN inscripcion i ON i.id_inscripcion = v.id_inscripcion   -- solo para enlazar a la ficha
            {_where(condiciones)}
            ORDER BY saldo_pendiente_bs DESC, estudiante""",
        parametros,
    )


@bp.route("/estado-cuenta")
@rol_requerido(*ROLES)
def estado_cuenta():
    filtros = leer_filtros_cuenta()
    filas = estado_de_cuenta(filtros)
    if quiere_csv():
        return descargar_csv("estado_de_cuenta", COLUMNAS_CUENTA, filas)
    totales = {c: sum((x[c] for x in filas), Decimal("0"))
               for c in ("total_exigible_bs", "total_pagado_bs", "saldo_pendiente_bs")}
    return render_template("reportes/estado_cuenta.html", filas=filas, f=filtros, totales=totales,
                           cursos=opciones_cursos(), estados=ESTADOS_INSCRIPCION, hoy=hoy_bolivia())


# ---------------------------------------------------------------------------
# 2) BOLETÍN TRIMESTRAL
# ---------------------------------------------------------------------------
COLUMNAS_BOLETIN = [
    ("trimestre", "Trimestre"), ("curso", "Curso"), ("estudiante", "Estudiante"), ("materia", "Materia"),
    ("docente", "Docente"), ("nota_ser", "Ser"), ("nota_saber", "Saber"), ("nota_hacer", "Hacer"),
    ("nota_decidir", "Decidir"), ("nota_autoevaluacion", "Autoev."), ("nota_trimestral", "Nota"),
    ("resultado", "Resultado"),
]


def leer_filtros_boletin(trimestres):
    a = request.args
    nombres = [t["nombre"] for t in trimestres]
    return {
        "curso": a.get("curso", ""),
        "trimestre": a.get("trimestre", "") if a.get("trimestre") in nombres else "",
        "q": " ".join(a.get("q", "").split())[:60],
    }


def boletin(f):
    """Filas de la vista (un curso es obligatorio para no mezclar todo el colegio)."""
    condiciones, parametros = ["curso = %s"], [f["curso"]]
    if f["trimestre"]:
        condiciones.append("trimestre = %s"); parametros.append(f["trimestre"])
    _filtro_texto(["estudiante"], f["q"], condiciones, parametros)
    return consultar_todos(
        f"""SELECT * FROM vw_boletin_trimestral {_where(condiciones)}
            ORDER BY estudiante, trimestre, materia""",
        parametros,
    )


def agrupar_boletines(filas):
    """[{estudiante, trimestre, curso, nivel, materias:[...], promedio}] - una tarjeta por boletín."""
    grupos = {}
    for fila in filas:
        clave = (fila["estudiante"], fila["trimestre"])
        if clave not in grupos:
            grupos[clave] = {"estudiante": fila["estudiante"], "trimestre": fila["trimestre"],
                             "estado_periodo": fila["estado_periodo"], "curso": fila["curso"],
                             "nivel": fila["nivel"], "materias": []}
        grupos[clave]["materias"].append(fila)
    for b in grupos.values():
        notas = [m["nota_trimestral"] for m in b["materias"] if m["valoracion_literal"] is None
                 and m["nota_trimestral"] is not None]
        b["promedio"] = (sum(notas) / len(notas)).quantize(Decimal("0.01")) if notas else None
    return list(grupos.values())


@bp.route("/boletin")
@rol_requerido(*ROLES)
def boletin_trimestral():
    trimestres = opciones_trimestres()
    filtros = leer_filtros_boletin(trimestres)
    cursos = opciones_cursos()
    if filtros["curso"] not in [c["curso"] for c in cursos]:
        filtros["curso"] = ""
    filas = boletin(filtros) if filtros["curso"] else []
    if quiere_csv() and filtros["curso"]:
        return descargar_csv("boletin", COLUMNAS_BOLETIN, filas)
    return render_template("reportes/boletin.html", boletines=agrupar_boletines(filas), f=filtros,
                           cursos=cursos, trimestres=trimestres)


# ---------------------------------------------------------------------------
# 3) RESUMEN DE ASISTENCIA (RN11: 3 atrasos = 1 falta)
# ---------------------------------------------------------------------------
COLUMNAS_ASISTENCIA = [
    ("curso", "Curso"), ("estudiante", "Estudiante"), ("materia", "Materia"), ("presentes", "Presentes"),
    ("licencias", "Licencias"), ("faltas", "Faltas"), ("atrasos", "Atrasos"),
    ("faltas_totales_computadas", "Faltas computadas"),
]


def leer_filtros_asistencia():
    a = request.args
    return {
        "q": " ".join(a.get("q", "").split())[:60],
        "curso": a.get("curso", ""),
        "materia": a.get("materia", ""),
        "faltas": a.get("faltas") == "1",
    }


def resumen_asistencia(f):
    condiciones, parametros = [], []
    _filtro_texto(["estudiante"], f["q"], condiciones, parametros)
    if f["curso"]:
        condiciones.append("curso = %s"); parametros.append(f["curso"])
    if f["materia"]:
        condiciones.append("materia = %s"); parametros.append(f["materia"])
    if f["faltas"]:
        condiciones.append("faltas_totales_computadas > 0")
    return consultar_todos(
        f"""SELECT * FROM vw_resumen_asistencia_materia {_where(condiciones)}
            ORDER BY faltas_totales_computadas DESC, curso, estudiante, materia""",
        parametros,
    )


@bp.route("/asistencia")
@rol_requerido(*ROLES)
def asistencia():
    filtros = leer_filtros_asistencia()
    filas = resumen_asistencia(filtros)
    if quiere_csv():
        return descargar_csv("asistencia", COLUMNAS_ASISTENCIA, filas)
    materias = [m["nombre"] for m in consultar_todos("SELECT nombre FROM materia ORDER BY nombre")]
    return render_template("reportes/asistencia.html", filas=filas, f=filtros,
                           cursos=opciones_cursos(), materias=materias)
