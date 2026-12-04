"""
cobros.py - Módulo de Caja: COBROS y RECIBOS (Blueprint)

Paso 7A: COBRAR en caja → un RECIBO por tutor, que puede pagar cuotas de
         varios hijos a la vez (como tu REC-2026-0002) y extras (como la
         Agenda del REC-2026-0004). Todo se guarda en UNA transacción:
            1. INSERT recibo            (número automático REC-AAAA-NNNN)
            2. INSERT detalle_recibo    (un renglón por cuota pagada)
            3. UPDATE cargo_estudiante  (baja el saldo: 'Pagado' o 'Parcial')
         Antes de guardar se muestra una REVISIÓN (igual que en inscripciones).
         Además: el RECIBO IMPRIMIBLE.

Paso 7B: LISTA de recibos con filtros (número/tutor, método, cajero, fechas),
         lo cobrado hoy y el desglose por método (cierre de caja). Solo LEE.

Reglas acordadas contigo:
  - Abonos permitidos: se puede pagar una parte de una cuota (queda 'Parcial').
  - Pago EN ORDEN obligatorio: no se puede pagar una cuota si una más antigua
    del mismo estudiante no queda pagada por completo. (Los extras son libres.)
  - Fecha pasada: Dirección y Secretaría pueden registrar un recibo en papel
    con su fecha real, pero deben escribir el motivo en la observación.
  - Extras (Agenda, Seguro, Certificado): se crean y se pagan en el mismo recibo.

Quién puede entrar: Dirección y Secretaría/Caja.
"""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from math import ceil

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from auth import rol_requerido
from db import ahora_bolivia, consultar_todos, consultar_uno, hoy_bolivia, obtener_conexion
from estudiantes import GESTION_ACTIVA, MESES, _escapar_like, _numero_o_none

# Sin url_prefix: este módulo atiende dos direcciones del menú: /cobros y /recibos
bp = Blueprint("cobros", __name__)

METODOS_PAGO = ["Efectivo", "QR", "Transferencia"]
# Cuotas que todavía se pueden cobrar (las 'No_Exigible' y 'Pagado' no)
COBRABLES = ["Pendiente", "Parcial", "Atrasado"]
OCUPAN_CUPO = ["Activo", "Oyente"]
MAX_EXTRAS = 10
# Número cualquiera que identifica el "turno" para numerar recibos (ver guardar_cobro)
LLAVE_NUMERACION = 7001


# ---------------------------------------------------------------------------
# Ayudantes
# ---------------------------------------------------------------------------
def leer_monto(texto):
    """
    Convierte lo que escribe el cajero en un Decimal con 2 decimales.
    Acepta "250", "250.50" o "250,50". Devuelve None si no es un monto válido.
    """
    texto = (texto or "").strip().replace(" ", "").replace(",", ".")
    try:
        monto = Decimal(texto)
    except InvalidOperation:
        return None
    if not monto.is_finite() or monto != monto.quantize(Decimal("0.01")):
        return None          # "abc", "NaN" o más de 2 decimales (ej. 10.555)
    return monto


def nombre_cuota(c):
    """'Mensualidad Escolar · Marzo 2026' o 'Matrícula Anual 2026'."""
    mes = f" · {MESES[c['mes_numero']]}" if c.get("mes_numero") else ""
    return f"{c['concepto']}{mes} {c['gestion']}"


# --- Monto en letras para el recibo: 758.40 → "SETECIENTOS CINCUENTA Y OCHO 40/100 BOLIVIANOS"
_UNIDADES = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce "
             "quince dieciséis diecisiete dieciocho diecinueve veinte veintiuno veintidós "
             "veintitrés veinticuatro veinticinco veintiséis veintisiete veintiocho veintinueve").split()
_DECENAS = {3: "treinta", 4: "cuarenta", 5: "cincuenta", 6: "sesenta",
            7: "setenta", 8: "ochenta", 9: "noventa"}
_CENTENAS = ["", "ciento", "doscientos", "trescientos", "cuatrocientos", "quinientos",
             "seiscientos", "setecientos", "ochocientos", "novecientos"]


def _hasta_999(n):
    if n == 100:
        return "cien"
    centena, resto = divmod(n, 100)
    partes = [_CENTENAS[centena]] if centena else []
    if resto:
        if resto < 30:
            partes.append(_UNIDADES[resto])
        else:
            decena, unidad = divmod(resto, 10)
            partes.append(_DECENAS[decena] + (f" y {_UNIDADES[unidad]}" if unidad else ""))
    return " ".join(partes)


def numero_a_letras(n):
    """Entero de 0 a 999.999 en palabras (ej. 1418 → 'mil cuatrocientos dieciocho')."""
    if n == 0:
        return "cero"
    if n >= 1_000_000:
        return str(n)
    miles, resto = divmod(n, 1000)
    partes = []
    if miles == 1:
        partes.append("mil")
    elif miles:
        texto = _hasta_999(miles)
        # Delante de "mil" se dice "veintiún mil" / "treinta y un mil"
        if texto.endswith("veintiuno"):
            texto = texto[:-9] + "veintiún"
        elif texto.endswith("uno"):
            texto = texto[:-3] + "un"
        partes.append(texto + " mil")
    if resto:
        partes.append(_hasta_999(resto))
    return " ".join(partes)


@bp.app_template_filter("en_letras")
def filtro_en_letras(monto):
    """Filtro de Jinja: {{ recibo.total_recibo | en_letras }}"""
    monto = Decimal(monto or 0)
    entero = int(monto)
    centavos = int((monto - entero) * 100)
    return f"{numero_a_letras(entero).upper()} {centavos:02d}/100 BOLIVIANOS"


# ---------------------------------------------------------------------------
# Lecturas (solo SELECT)
# ---------------------------------------------------------------------------
def buscar_tutores(q):
    """
    Tutores que coinciden con la búsqueda (nombre o CI del tutor, o nombre de un
    hijo), con lo que deben en total. Sin búsqueda: los que más deben primero.
    """
    condicion, parametros = "", [COBRABLES]
    if q:
        patron = f"%{_escapar_like(q)}%"
        condicion = """
            WHERE t.nombre_completo ILIKE %s OR t.ci ILIKE %s
               OR EXISTS (SELECT 1 FROM estudiante e2
                          WHERE e2.id_tutor = t.id_tutor AND e2.nombre_completo ILIKE %s)
        """
        parametros += [patron, patron, patron]
    return consultar_todos(
        f"""
        SELECT t.id_tutor, t.nombre_completo, t.ci, t.telefono,
               (SELECT string_agg(e.nombre_completo, ', ' ORDER BY e.nombre_completo)
                  FROM estudiante e WHERE e.id_tutor = t.id_tutor) AS hijos,
               COALESCE((SELECT SUM(c.saldo_pendiente)
                           FROM cargo_estudiante c
                           JOIN inscripcion i ON i.id_inscripcion = c.id_inscripcion
                           JOIN estudiante e  ON e.id_estudiante = i.id_estudiante
                          WHERE e.id_tutor = t.id_tutor AND c.estado = ANY(%s)), 0) AS deuda
        FROM tutor t
        {condicion}
        ORDER BY deuda DESC, t.nombre_completo
        LIMIT 20
        """,
        parametros,
    )


def datos_tutor(id_tutor):
    return consultar_uno(
        "SELECT id_tutor, nombre_completo, parentesco, ci, telefono FROM tutor WHERE id_tutor = %s",
        (id_tutor,),
    )


def cuotas_pendientes(id_tutor):
    """
    Todas las cuotas con saldo de TODOS los hijos del tutor (de cualquier gestión),
    de la más antigua a la más nueva por estudiante. Ese orden es el que exige
    la regla de "pago en orden".
    """
    cuotas = consultar_todos(
        """
        SELECT c.id_cargo, e.id_estudiante, e.nombre_completo AS estudiante,
               g.nombre || ' ' || p.letra AS curso, ge.anio AS gestion,
               cc.nombre AS concepto, cc.tipo_concepto, c.mes_numero,
               c.fecha_vencimiento, c.monto_final, c.saldo_pendiente, c.estado
        FROM cargo_estudiante c
        JOIN inscripcion i     ON i.id_inscripcion = c.id_inscripcion
        JOIN estudiante e      ON e.id_estudiante = i.id_estudiante
        JOIN gestion ge        ON ge.id_gestion = i.id_gestion
        JOIN paralelo p        ON p.id_paralelo = i.id_paralelo
        JOIN grado g           ON g.id_grado = p.id_grado
        JOIN concepto_cobro cc ON cc.id_concepto = c.id_concepto
        WHERE e.id_tutor = %s AND c.estado = ANY(%s) AND c.saldo_pendiente > 0
        ORDER BY e.nombre_completo, e.id_estudiante, c.fecha_vencimiento,
                 (cc.tipo_concepto <> 'Matricula'), c.mes_numero NULLS FIRST, c.id_cargo
        """,
        (id_tutor, COBRABLES),
    )
    hoy = hoy_bolivia()
    posicion = {}   # contador por estudiante para numerar el orden de pago
    for c in cuotas:
        c["nombre"] = nombre_cuota(c)
        c["vencida"] = c["fecha_vencimiento"] < hoy   # se MUESTRA como atrasada (no cambia la BD)
        if c["tipo_concepto"] == "Extra":
            c["orden"] = None                          # los extras no siguen el orden
        else:
            c["orden"] = posicion.get(c["id_estudiante"], 0)
            posicion[c["id_estudiante"]] = c["orden"] + 1
    return cuotas


def agrupar_por_estudiante(cuotas):
    """[{id_estudiante, estudiante, curso, cuotas: [...]}, ...] para la plantilla."""
    grupos = []
    for c in cuotas:
        if not grupos or grupos[-1]["id_estudiante"] != c["id_estudiante"]:
            grupos.append({"id_estudiante": c["id_estudiante"], "estudiante": c["estudiante"],
                           "curso": c["curso"], "cuotas": []})
        grupos[-1]["cuotas"].append(c)
    return grupos


def hijos_para_extras(id_tutor):
    """Hijos inscritos (Activo u Oyente) en la gestión activa: a ellos se les puede cobrar un extra."""
    return consultar_todos(
        f"""
        SELECT e.id_estudiante, e.nombre_completo, i.id_inscripcion
        FROM estudiante e
        JOIN inscripcion i ON i.id_estudiante = e.id_estudiante
        WHERE e.id_tutor = %s AND i.id_gestion = {GESTION_ACTIVA} AND i.estado = ANY(%s)
        ORDER BY e.nombre_completo
        """,
        (id_tutor, OCUPAN_CUPO),
    )


def conceptos_extra():
    return consultar_todos(
        "SELECT id_concepto, nombre, monto_referencial FROM concepto_cobro "
        "WHERE tipo_concepto = 'Extra' ORDER BY nombre"
    )


# ---------------------------------------------------------------------------
# Leer lo que eligió el cajero (sirve para "Revisar", "Corregir" y "Confirmar")
# ---------------------------------------------------------------------------
def leer_eleccion(formulario):
    """
    elegidas = {id_cargo: "monto escrito"} de las cuotas marcadas
    extras   = [{"id_estudiante", "id_concepto", "monto"}] (textos tal cual)
    """
    elegidas = {}
    for valor in formulario.getlist("cargo"):
        id_cargo = _numero_o_none(valor)
        if id_cargo:
            elegidas[id_cargo] = formulario.get(f"monto_{id_cargo}", "").strip()
    extras = []
    for est, con, monto in zip(formulario.getlist("extra_estudiante"),
                               formulario.getlist("extra_concepto"),
                               formulario.getlist("extra_monto")):
        if est or con or monto.strip():     # se ignoran las filas totalmente vacías
            extras.append({"id_estudiante": est, "id_concepto": con, "monto": monto.strip()})
    return elegidas, extras


def calcular_cobro(tutor, formulario):
    """
    Revisa TODO y calcula el recibo que se guardaría (sin guardar nada).
    Devuelve (plan, errores). Al confirmar se vuelve a llamar: se recalcula
    con los datos FRESCOS de la base, nunca con valores escondidos del navegador.
    """
    errores = {}
    elegidas, extras_form = leer_eleccion(formulario)
    cuotas = cuotas_pendientes(tutor["id_tutor"])
    por_id = {c["id_cargo"]: c for c in cuotas}

    # --- 1. Cuotas marcadas: que sean de este tutor y con un monto válido ---
    abonos = {}
    for id_cargo, texto in elegidas.items():
        c = por_id.get(id_cargo)
        if c is None:
            errores["cuotas"] = "Una de las cuotas elegidas ya no tiene saldo o no es de este tutor. Vuelve a revisar."
            continue
        monto = leer_monto(texto)
        if monto is None or monto <= 0:
            errores[f"monto_{id_cargo}"] = f"{c['estudiante']} - {c['nombre']}: escribe un monto válido (ej. 250.50)."
        elif monto > c["saldo_pendiente"]:
            errores[f"monto_{id_cargo}"] = (f"{c['estudiante']} - {c['nombre']}: el monto supera el saldo "
                                            f"(Bs {c['saldo_pendiente']}).")
        else:
            abonos[id_cargo] = monto

    # --- 2. Regla de PAGO EN ORDEN (por estudiante; los extras no cuentan) ---
    primera_incompleta = {}   # por estudiante: la cuota más antigua que NO queda pagada entera
    for c in cuotas:
        if c["orden"] is None:
            continue
        abono = abonos.get(c["id_cargo"], Decimal("0"))
        anterior = primera_incompleta.get(c["id_estudiante"])
        if abono > 0 and anterior is not None:
            errores[f"orden_{c['id_estudiante']}"] = (
                f"{c['estudiante']}: para pagar «{c['nombre']}» primero debe quedar pagada "
                f"por completo «{anterior['nombre']}» (el pago es en orden).")
        if abono < c["saldo_pendiente"] and anterior is None:
            primera_incompleta[c["id_estudiante"]] = c

    # --- 3. Extras: estudiante inscrito de este tutor + concepto Extra + monto ---
    hijos = {h["id_estudiante"]: h for h in hijos_para_extras(tutor["id_tutor"])}
    conceptos = {c["id_concepto"]: c for c in conceptos_extra()}
    extras = []
    if len(extras_form) > MAX_EXTRAS:
        errores["extras"] = f"Máximo {MAX_EXTRAS} extras por recibo."
    for n, ex in enumerate(extras_form[:MAX_EXTRAS], start=1):
        hijo = hijos.get(_numero_o_none(ex["id_estudiante"]))
        concepto = conceptos.get(_numero_o_none(ex["id_concepto"]))
        monto = leer_monto(ex["monto"])
        if hijo is None or concepto is None:
            errores[f"extra_{n}"] = f"Extra {n}: elige el estudiante y el concepto."
        elif monto is None or not (0 < monto <= 10000):
            errores[f"extra_{n}"] = f"Extra {n}: escribe un monto válido entre 0,01 y 10.000."
        else:
            extras.append({"id_inscripcion": hijo["id_inscripcion"], "estudiante": hijo["nombre_completo"],
                           "id_concepto": concepto["id_concepto"], "concepto": concepto["nombre"],
                           "monto": monto})

    if not abonos and not extras and not errores:
        errores["cuotas"] = "Marca al menos una cuota o agrega un extra."

    # --- 4. Método de pago, fecha y observación ---
    metodo = formulario.get("metodo_pago", "")
    if metodo not in METODOS_PAGO:
        errores["metodo_pago"] = "Elige el método de pago."

    observacion = " ".join(formulario.get("observacion", "").split())   # quita espacios de más
    if len(observacion) > 200:
        errores["observacion"] = "La observación puede tener hasta 200 caracteres."

    fecha_pasada = formulario.get("fecha_pasada") == "1"
    if fecha_pasada:
        anio = (consultar_uno(f"SELECT anio FROM gestion WHERE id_gestion = {GESTION_ACTIVA}") or {}).get("anio")
        try:
            fecha = datetime.fromisoformat(formulario.get("fecha_emision", "")).replace(second=0, microsecond=0)
        except ValueError:
            fecha = None
            errores["fecha_emision"] = "Escribe la fecha y hora del recibo en papel."
        if fecha and fecha > ahora_bolivia():
            errores["fecha_emision"] = "La fecha del recibo no puede ser futura."
        elif fecha and anio and fecha.year < anio - 1:
            errores["fecha_emision"] = f"La fecha es demasiado antigua para la gestión {anio}."
        if len(observacion) < 5:
            errores["observacion"] = "Con fecha pasada, explica el motivo (ej. «Recibo en papel Nº 123»)."
    else:
        fecha = ahora_bolivia()   # la hora REAL de Bolivia en el momento de guardar

    if errores:
        return None, errores

    items = []
    for c in cuotas:
        if c["id_cargo"] in abonos:
            abono = abonos[c["id_cargo"]]
            queda = c["saldo_pendiente"] - abono
            items.append({**c, "abono": abono, "queda": queda,
                          "estado_nuevo": "Pagado" if queda == 0 else "Parcial"})
    plan = {
        "tutor": tutor, "items": items, "extras": extras,
        "metodo_pago": metodo, "fecha": fecha, "fecha_pasada": fecha_pasada,
        "observacion": observacion or None,
        "total": sum(i["abono"] for i in items) + sum(e["monto"] for e in extras),
    }
    return plan, {}


# ---------------------------------------------------------------------------
# GUARDAR - ESTO SÍ ESCRIBE EN LA BD (una sola transacción)
# ---------------------------------------------------------------------------
def guardar_cobro(plan, id_usuario):
    """
    Guarda el recibo completo. Si cualquier paso falla, no queda NADA guardado
    (el "with" hace ROLLBACK). Devuelve (id_recibo, numero_recibo).
    """
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            # a) "Pedir turno" para numerar: si dos cajeros guardan a la vez, el
            #    segundo espera a que el primero termine. Así nunca se repite un número.
            #    (El turno se suelta solo al terminar la transacción.)
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", (LLAVE_NUMERACION,))

            # b) Bloquear las cuotas y comprobar que nadie las cobró mientras tanto
            ids = [i["id_cargo"] for i in plan["items"]]
            if ids:
                cursor.execute(
                    "SELECT id_cargo, saldo_pendiente, estado FROM cargo_estudiante "
                    "WHERE id_cargo = ANY(%s) FOR UPDATE",
                    (ids,),
                )
                actuales = {f["id_cargo"]: f for f in cursor.fetchall()}
                for item in plan["items"]:
                    f = actuales.get(item["id_cargo"])
                    if f is None or f["estado"] not in COBRABLES or f["saldo_pendiente"] != item["saldo_pendiente"]:
                        raise ValueError("Otra persona registró un pago de estas cuotas hace un momento. "
                                         "Revisa los saldos actualizados.")

            detalles = [(i["id_cargo"], i["abono"]) for i in plan["items"]]

            # c) Extras: se crea su cargo ya pagado (saldo 0) y entra al mismo recibo
            for ex in plan["extras"]:
                cursor.execute(
                    """
                    INSERT INTO cargo_estudiante (id_inscripcion, id_concepto, mes_numero, fecha_vencimiento,
                                                  monto_base, descuento_hermano, descuento_anticipado,
                                                  monto_final, saldo_pendiente, estado)
                    VALUES (%s, %s, NULL, %s, %s, 0, 0, %s, 0, 'Pagado')
                    RETURNING id_cargo
                    """,
                    (ex["id_inscripcion"], ex["id_concepto"], plan["fecha"].date(), ex["monto"], ex["monto"]),
                )
                detalles.append((cursor.fetchone()["id_cargo"], ex["monto"]))

            # d) Siguiente número del año del recibo: REC-2026-0006, REC-2026-0007...
            prefijo = f"REC-{plan['fecha'].year}-"
            cursor.execute("SELECT numero_recibo FROM recibo WHERE numero_recibo LIKE %s", (prefijo + "%",))
            usados = [int(f["numero_recibo"][len(prefijo):]) for f in cursor.fetchall()
                      if f["numero_recibo"][len(prefijo):].isdigit()]
            numero = f"{prefijo}{max(usados, default=0) + 1:04d}"

            # e) Cabecera del recibo
            cursor.execute(
                """
                INSERT INTO recibo (numero_recibo, id_tutor, id_usuario, fecha_emision,
                                    metodo_pago, total_recibo, observacion)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING id_recibo
                """,
                (numero, plan["tutor"]["id_tutor"], id_usuario, plan["fecha"],
                 plan["metodo_pago"], plan["total"], plan["observacion"]),
            )
            id_recibo = cursor.fetchone()["id_recibo"]

            # f) Detalle: qué cuota pagó cuánto
            cursor.executemany(
                "INSERT INTO detalle_recibo (id_recibo, id_cargo, monto_abonado) VALUES (%s, %s, %s)",
                [(id_recibo, id_cargo, monto) for id_cargo, monto in detalles],
            )

            # g) Bajar el saldo de cada cuota. En el SET, "saldo_pendiente" es el valor
            #    de ANTES, por eso el CASE decide bien si queda 'Pagado' o 'Parcial'.
            cursor.executemany(
                """
                UPDATE cargo_estudiante
                SET saldo_pendiente = saldo_pendiente - %s,
                    estado = CASE WHEN saldo_pendiente - %s = 0 THEN 'Pagado' ELSE 'Parcial' END
                WHERE id_cargo = %s
                """,
                [(i["abono"], i["abono"], i["id_cargo"]) for i in plan["items"]],
            )
    return id_recibo, numero


# ---------------------------------------------------------------------------
# RUTAS
# ---------------------------------------------------------------------------
@bp.route("/cobros/", methods=["GET", "POST"])
@rol_requerido("Direccion", "Secretaria_Caja")
def caja():
    # Paso 1: sin tutor elegido → buscador de tutores
    id_tutor = _numero_o_none(request.values.get("tutor"))
    if not id_tutor:
        q = request.args.get("q", "").strip()[:60]
        return render_template("cobros/caja.html", tutor=None, q=q, tutores=buscar_tutores(q))

    tutor = datos_tutor(id_tutor)
    if tutor is None:
        abort(404)

    valores, errores, plan = {"metodo_pago": "Efectivo"}, {}, None
    if request.method == "POST":
        valores = request.form
        plan, errores = calcular_cobro(tutor, request.form)
        accion = request.form.get("accion")
        if plan and accion == "confirmar":
            try:
                id_recibo, numero = guardar_cobro(plan, g.usuario["id_usuario"])
            except ValueError as error:          # alguien cobró lo mismo a la vez
                errores, plan = {"general": str(error)}, None
            else:
                flash(f"Recibo {numero} registrado por Bs {plan['total']:.2f}.", "exito")
                return redirect(url_for("cobros.recibo", id_recibo=id_recibo))
        elif accion == "corregir":
            plan = None

    elegidas, extras = leer_eleccion(request.form) if request.method == "POST" else ({}, [])
    cuotas = cuotas_pendientes(id_tutor)
    return render_template(
        "cobros/caja.html",
        tutor=tutor, grupos=agrupar_por_estudiante(cuotas),
        valores=valores, errores=errores, plan=plan,
        elegidas=elegidas, extras=extras,
        hijos=hijos_para_extras(id_tutor), conceptos=conceptos_extra(),
        metodos=METODOS_PAGO, meses=MESES,
        ahora=ahora_bolivia().strftime("%Y-%m-%dT%H:%M"),
    ), (400 if errores else 200)


def datos_recibo(id_recibo):
    recibo = consultar_uno(
        """
        SELECT r.id_recibo, r.numero_recibo, r.fecha_emision, r.metodo_pago,
               r.total_recibo, r.observacion,
               t.id_tutor, t.nombre_completo AS tutor, t.ci AS ci_tutor, t.telefono,
               u.nombre_completo AS cajero
        FROM recibo r
        JOIN tutor t   ON t.id_tutor = r.id_tutor
        JOIN usuario u ON u.id_usuario = r.id_usuario
        WHERE r.id_recibo = %s
        """,
        (id_recibo,),
    )
    if recibo is None:
        return None, []
    detalles = consultar_todos(
        """
        SELECT e.nombre_completo AS estudiante, g.nombre || ' ' || p.letra AS curso,
               ge.anio AS gestion, cc.nombre AS concepto, c.mes_numero,
               c.monto_final, d.monto_abonado
        FROM detalle_recibo d
        JOIN cargo_estudiante c ON c.id_cargo = d.id_cargo
        JOIN concepto_cobro cc  ON cc.id_concepto = c.id_concepto
        JOIN inscripcion i      ON i.id_inscripcion = c.id_inscripcion
        JOIN estudiante e       ON e.id_estudiante = i.id_estudiante
        JOIN gestion ge         ON ge.id_gestion = i.id_gestion
        JOIN paralelo p         ON p.id_paralelo = i.id_paralelo
        JOIN grado g            ON g.id_grado = p.id_grado
        WHERE d.id_recibo = %s
        ORDER BY e.nombre_completo, c.fecha_vencimiento, d.id_detalle
        """,
        (id_recibo,),
    )
    return recibo, detalles


# ---------------------------------------------------------------------------
# LISTA DE RECIBOS (Paso 7B) - solo LEE la base
# ---------------------------------------------------------------------------
RECIBOS_POR_PAGINA = 15


def _fecha_o_none(texto):
    try:
        return date.fromisoformat(texto or "")
    except ValueError:
        return None


def leer_filtros_recibos():
    metodo = request.args.get("metodo", "")
    return {
        "q": request.args.get("q", "").strip()[:60],
        "metodo": metodo if metodo in METODOS_PAGO else "",
        "cajero": _numero_o_none(request.args.get("cajero")),
        "desde": _fecha_o_none(request.args.get("desde")),
        "hasta": _fecha_o_none(request.args.get("hasta")),
        "pagina": max(_numero_o_none(request.args.get("pagina")) or 1, 1),
    }


def buscar_recibos(filtros):
    """Recibos según los filtros + totales del filtro y desglose por método."""
    condiciones, parametros = ["TRUE"], []
    if filtros["q"]:
        patron = f"%{_escapar_like(filtros['q'])}%"
        condiciones.append("(r.numero_recibo ILIKE %s OR t.nombre_completo ILIKE %s)")
        parametros += [patron, patron]
    if filtros["metodo"]:
        condiciones.append("r.metodo_pago = %s")
        parametros.append(filtros["metodo"])
    if filtros["cajero"]:
        condiciones.append("r.id_usuario = %s")
        parametros.append(filtros["cajero"])
    # Rango de fechas: "hasta" incluye TODO ese día (< día siguiente a las 00:00)
    if filtros["desde"]:
        condiciones.append("r.fecha_emision >= %s")
        parametros.append(filtros["desde"])
    if filtros["hasta"]:
        condiciones.append("r.fecha_emision < %s::date + 1")
        parametros.append(filtros["hasta"])

    desde = f"""
        FROM recibo r
        JOIN tutor t   ON t.id_tutor = r.id_tutor
        JOIN usuario u ON u.id_usuario = r.id_usuario
        WHERE {" AND ".join(condiciones)}
    """
    totales = consultar_uno(
        f"SELECT COUNT(*) AS cantidad, COALESCE(SUM(r.total_recibo), 0) AS total {desde}", parametros
    )
    por_metodo = consultar_todos(
        f"""SELECT r.metodo_pago, COUNT(*) AS cantidad, SUM(r.total_recibo) AS total
            {desde} GROUP BY r.metodo_pago ORDER BY total DESC""",
        parametros,
    )
    paginas = max(ceil(totales["cantidad"] / RECIBOS_POR_PAGINA), 1)
    pagina = min(filtros["pagina"], paginas)
    recibos = consultar_todos(
        f"""
        SELECT r.id_recibo, r.numero_recibo, r.fecha_emision, r.metodo_pago,
               r.total_recibo, r.observacion, t.nombre_completo AS tutor,
               u.nombre_completo AS cajero,
               (SELECT string_agg(DISTINCT e.nombre_completo, ', ')
                  FROM detalle_recibo d
                  JOIN cargo_estudiante c ON c.id_cargo = d.id_cargo
                  JOIN inscripcion i      ON i.id_inscripcion = c.id_inscripcion
                  JOIN estudiante e       ON e.id_estudiante = i.id_estudiante
                 WHERE d.id_recibo = r.id_recibo) AS estudiantes
        {desde}
        ORDER BY r.fecha_emision DESC, r.id_recibo DESC
        LIMIT %s OFFSET %s
        """,
        parametros + [RECIBOS_POR_PAGINA, (pagina - 1) * RECIBOS_POR_PAGINA],
    )
    return {"recibos": recibos, "total": totales["cantidad"], "monto": totales["total"],
            "por_metodo": por_metodo, "pagina": pagina, "paginas": paginas,
            "por_pagina": RECIBOS_POR_PAGINA}


@bp.route("/recibos/")
@rol_requerido("Direccion", "Secretaria_Caja")
def recibos():
    filtros = leer_filtros_recibos()
    hoy = hoy_bolivia()
    cobrado_hoy = consultar_uno(
        """SELECT COUNT(*) AS cantidad, COALESCE(SUM(total_recibo), 0) AS total
           FROM recibo WHERE fecha_emision >= %s AND fecha_emision < %s::date + 1""",
        (hoy, hoy),
    )
    cajeros = consultar_todos(
        "SELECT id_usuario, nombre_completo FROM usuario "
        "WHERE rol = ANY(%s) ORDER BY nombre_completo",
        (["Direccion", "Secretaria_Caja"],),
    )
    return render_template(
        "cobros/recibos.html",
        resultado=buscar_recibos(filtros), filtros=filtros, hoy=hoy,
        cobrado_hoy=cobrado_hoy, cajeros=cajeros, metodos=METODOS_PAGO,
    )


@bp.route("/recibos/<int:id_recibo>")
@rol_requerido("Direccion", "Secretaria_Caja")
def recibo(id_recibo):
    datos, detalles = datos_recibo(id_recibo)
    if datos is None:
        abort(404)
    return render_template("cobros/recibo.html", recibo=datos, detalles=detalles, meses=MESES)
