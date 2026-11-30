-- ============================================================================
-- PROYECTO: Base de Datos - Colegio Fielding Bolivia
-- ARCHIVO:  03_consultas.sql (15 Consultas de Negocio: Cobros, Notas y Asistencia)
-- ============================================================================

-- ============================================================================
-- BLOQUE 1: CONSULTAS DE INSCRIPCIONES, CUPOS Y FAMILIAS (RF01, RF05)
-- ============================================================================

-- Q1. Padrón de estudiantes activos con edad calculada a la fecha actual (JOIN + AGE + COALESCE)
SELECT
    e.nombre_completo AS estudiante,
    n.nombre AS nivel,
    g.nombre AS grado,
    COALESCE(e.ci, e.rude, 'SIN DOCUMENTO') AS identificacion,
    EXTRACT(YEAR FROM AGE(CURRENT_DATE, e.fecha_nacimiento))::int AS edad_actual,
    t.nombre_completo AS tutor,
    COALESCE(t.telefono, 'SIN TELÉFONO') AS telefono_tutor
FROM inscripcion i
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN tutor t ON e.id_tutor = t.id_tutor
JOIN paralelo p ON i.id_paralelo = p.id_paralelo
JOIN grado g ON p.id_grado = g.id_grado
JOIN nivel n ON g.id_nivel = n.id_nivel
WHERE i.estado IN ('Activo', 'Oyente')
ORDER BY n.id_nivel, g.numero_orden, e.nombre_completo;

-- Q2. Disponibilidad de cupos por curso y paralelo en la Gestión 2026 (LEFT JOIN + GROUP BY + CASE WHEN)
SELECT
    n.nombre AS nivel,
    g.nombre AS curso,
    p.letra AS paralelo,
    p.cupo_maximo,
    COUNT(i.id_inscripcion) AS inscritos_activos,
    (p.cupo_maximo - COUNT(i.id_inscripcion)) AS cupos_disponibles,
    CASE
        WHEN COUNT(i.id_inscripcion) >= p.cupo_maximo THEN 'LLENO'
        WHEN COUNT(i.id_inscripcion) >= 30 THEN 'ALTA DEMANDA'
        ELSE 'CON CUPOS'
    END AS estado_aula
FROM paralelo p
JOIN grado g ON p.id_grado = g.id_grado
JOIN nivel n ON g.id_nivel = n.id_nivel
LEFT JOIN inscripcion i
    ON p.id_paralelo = i.id_paralelo
    AND i.estado IN ('Activo', 'Oyente')
GROUP BY n.id_nivel, n.nombre, g.numero_orden, g.nombre, p.letra, p.cupo_maximo
ORDER BY n.id_nivel, g.numero_orden;

-- Q3. Familias con más de 1 hijo inscrito y descuentos aplicados por hermanos (GROUP BY + HAVING)
SELECT
    t.nombre_completo AS tutor,
    COALESCE(t.telefono, 'SIN TELÉFONO') AS telefono,
    COUNT(i.id_inscripcion) AS cantidad_hijos,
    STRING_AGG(e.nombre_completo || ' (' || i.porcentaje_descuento || '%)', ' | ') AS detalle_hijos_descuento
FROM tutor t
JOIN estudiante e ON t.id_tutor = e.id_tutor
JOIN inscripcion i ON e.id_estudiante = i.id_estudiante
WHERE i.estado = 'Activo'
GROUP BY t.id_tutor, t.nombre_completo, t.telefono
HAVING COUNT(i.id_inscripcion) > 1
ORDER BY cantidad_hijos DESC, t.nombre_completo;

-- Q4. Auditoría de estudiantes retirados y cuotas congeladas como 'No_Exigible' (RN05)
SELECT
    e.nombre_completo AS estudiante,
    g.nombre AS curso,
    TO_CHAR(i.fecha_retiro, 'DD/MM/YYYY') AS fecha_retiro,
    COUNT(c.id_cargo) FILTER (WHERE c.estado = 'Pagado') AS cuotas_pagadas,
    COUNT(c.id_cargo) FILTER (WHERE c.estado = 'Atrasado') AS cuotas_pendientes_al_retiro,
    COUNT(c.id_cargo) FILTER (WHERE c.estado = 'No_Exigible') AS cuotas_congeladas
FROM inscripcion i
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN paralelo p ON i.id_paralelo = p.id_paralelo
JOIN grado g ON p.id_grado = g.id_grado
LEFT JOIN cargo_estudiante c ON i.id_inscripcion = c.id_inscripcion
WHERE i.estado = 'Retirado'
GROUP BY e.nombre_completo, g.nombre, i.fecha_retiro;

-- ============================================================================
-- BLOQUE 2: CONSULTAS DE CAJA, COBROS Y MOROSIDAD (RF02, RF04, RF05)
-- ============================================================================

-- Q5. Estado de cuenta consolidado por estudiante activo (Excluyendo cuotas congeladas 'No_Exigible')
SELECT
    e.nombre_completo AS estudiante,
    g.nombre AS curso,
    t.nombre_completo AS tutor,
    SUM(c.monto_final) AS total_facturable_bs,
    SUM(c.monto_final - c.saldo_pendiente) AS total_pagado_bs,
    SUM(c.saldo_pendiente) AS saldo_deudor_bs,
    CASE
        WHEN SUM(c.saldo_pendiente) = 0 THEN 'AL DÍA'
        ELSE 'CON SALDO PENDIENTE'
    END AS situacion_financiera
FROM inscripcion i
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN tutor t ON e.id_tutor = t.id_tutor
JOIN paralelo p ON i.id_paralelo = p.id_paralelo
JOIN grado g ON p.id_grado = g.id_grado
JOIN cargo_estudiante c ON i.id_inscripcion = c.id_inscripcion
WHERE c.estado <> 'No_Exigible'
GROUP BY e.nombre_completo, g.nombre, t.nombre_completo
ORDER BY saldo_deudor_bs DESC, e.nombre_completo;

-- Q6. Listado de morosidad vencida para notificación a padres (WHERE saldo_pendiente > 0)
SELECT
    t.nombre_completo AS tutor,
    COALESCE(t.telefono, 'SIN TELÉFONO') AS telefono,
    e.nombre_completo AS estudiante,
    g.nombre AS curso,
    cc.nombre AS concepto,
    c.mes_numero AS mes,
    TO_CHAR(c.fecha_vencimiento, 'DD/MM/YYYY') AS vencimiento,
    c.saldo_pendiente AS deuda_bs,
    c.estado
FROM cargo_estudiante c
JOIN inscripcion i ON c.id_inscripcion = i.id_inscripcion
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN tutor t ON e.id_tutor = t.id_tutor
JOIN paralelo p ON i.id_paralelo = p.id_paralelo
JOIN grado g ON p.id_grado = g.id_grado
JOIN concepto_cobro cc ON c.id_concepto = cc.id_concepto
WHERE c.saldo_pendiente > 0
  AND c.estado IN ('Atrasado', 'Parcial', 'Pendiente')
ORDER BY c.fecha_vencimiento ASC;

-- Q7. Recaudación por mes y método de pago (DATE_TRUNC + GROUP BY + SUM)
SELECT
    DATE_TRUNC('month', r.fecha_emision)::date AS mes_recaudacion,
    r.metodo_pago,
    COUNT(r.id_recibo) AS cantidad_recibos,
    SUM(r.total_recibo) AS total_ingresos_bs
FROM recibo r
GROUP BY 1, r.metodo_pago
ORDER BY 1, total_ingresos_bs DESC;

-- Q8. Auditoría de integridad de recibos: verificar que total_recibo coincida con la suma de detalle_recibo
SELECT
    r.numero_recibo,
    t.nombre_completo AS tutor,
    u.nombre_completo AS cajero_emisor,
    r.total_recibo AS total_cabecera,
    SUM(dr.monto_abonado) AS suma_detalles,
    (r.total_recibo - SUM(dr.monto_abonado)) AS diferencia
FROM recibo r
JOIN tutor t ON r.id_tutor = t.id_tutor
JOIN usuario u ON r.id_usuario = u.id_usuario
JOIN detalle_recibo dr ON r.id_recibo = dr.id_recibo
GROUP BY r.numero_recibo, t.nombre_completo, u.nombre_completo, r.total_recibo
ORDER BY r.numero_recibo;

-- Q9. Estudiantes con pagos superiores al promedio de cargos cobrados (Subconsulta en WHERE)
SELECT
    e.nombre_completo AS estudiante,
    cc.nombre AS concepto,
    c.monto_final AS monto_pagado_bs
FROM cargo_estudiante c
JOIN inscripcion i ON c.id_inscripcion = i.id_inscripcion
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN concepto_cobro cc ON c.id_concepto = cc.id_concepto
WHERE c.estado = 'Pagado'
  AND c.monto_final > (
      SELECT AVG(monto_final)
      FROM cargo_estudiante
      WHERE estado = 'Pagado'
  )
ORDER BY c.monto_final DESC;

-- ============================================================================
-- BLOQUE 3: CONSULTAS ACADÉMICAS: CALIFICACIONES Y ASISTENCIAS (RF06, RF07)
-- ============================================================================

-- Q10. Boletín trimestral desglosado por dimensiones (Ser, Saber, Hacer, Decidir + Autoevaluación)
SELECT
    per.nombre AS trimestre,
    g.nombre AS curso,
    e.nombre_completo AS estudiante,
    m.nombre AS materia,
    d.nombre_completo AS docente,
    COALESCE(cal.nota_ser::text, '-') AS ser,
    COALESCE(cal.nota_saber::text, '-') AS saber,
    COALESCE(cal.nota_hacer::text, '-') AS hacer,
    COALESCE(cal.nota_decidir::text, '-') AS decidir,
    COALESCE(cal.nota_autoevaluacion::text, '-') AS autoeval,
    COALESCE(cal.nota_trimestral::text, cal.valoracion_literal) AS calificacion_final,
    CASE
        WHEN cal.valoracion_literal IS NOT NULL THEN 'EVALUACIÓN INICIAL'
        WHEN cal.nota_trimestral >= 51 AND cal.tuvo_recuperacion THEN 'APROBADO (CON RECUPERACIÓN)'
        WHEN cal.nota_trimestral >= 51 THEN 'APROBADO'
        ELSE 'REPROBADO'
    END AS estado_academico
FROM calificacion cal
JOIN inscripcion i ON cal.id_inscripcion = i.id_inscripcion
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN periodo per ON cal.id_periodo = per.id_periodo
JOIN asignacion_materia am ON cal.id_asignacion = am.id_asignacion
JOIN paralelo p ON am.id_paralelo = p.id_paralelo
JOIN grado g ON p.id_grado = g.id_grado
JOIN materia m ON am.id_materia = m.id_materia
JOIN docente d ON am.id_docente = d.id_docente
ORDER BY per.numero_periodo, g.numero_orden, e.nombre_completo, m.nombre;

-- Q11. Rendimiento promedio por materia y docente en Primaria y Secundaria (GROUP BY + ROUND)
SELECT
    m.nombre AS materia,
    d.nombre_completo AS docente,
    COUNT(cal.id_calificacion) AS evaluaciones_registradas,
    ROUND(AVG(cal.nota_trimestral), 2) AS promedio_nota,
    MIN(cal.nota_trimestral) AS nota_minima,
    MAX(cal.nota_trimestral) AS nota_maxima
FROM calificacion cal
JOIN asignacion_materia am ON cal.id_asignacion = am.id_asignacion
JOIN materia m ON am.id_materia = m.id_materia
JOIN docente d ON am.id_docente = d.id_docente
WHERE cal.nota_trimestral IS NOT NULL
GROUP BY m.nombre, d.nombre_completo
ORDER BY promedio_nota DESC;

-- Q12. Control de asistencia por estudiante y materia con conversión de 3 atrasos = 1 falta (RN11)
SELECT
    g.nombre AS curso,
    e.nombre_completo AS estudiante,
    m.nombre AS materia,
    COUNT(*) FILTER (WHERE a.estado = 'Presente') AS presentes,
    COUNT(*) FILTER (WHERE a.estado = 'Licencia') AS licencias,
    COUNT(*) FILTER (WHERE a.estado = 'Falta') AS faltas_directas,
    COUNT(*) FILTER (WHERE a.estado = 'Atraso') AS atrasos,
    (COUNT(*) FILTER (WHERE a.estado = 'Falta') + (COUNT(*) FILTER (WHERE a.estado = 'Atraso') / 3)) AS total_faltas_computadas,
    CASE
        WHEN (COUNT(*) FILTER (WHERE a.estado = 'Falta') + (COUNT(*) FILTER (WHERE a.estado = 'Atraso') / 3)) >= 2
            THEN 'NOTIFICAR A TUTOR'
        ELSE 'NORMAL'
    END AS alerta_asistencia
FROM asistencia a
JOIN inscripcion i ON a.id_inscripcion = i.id_inscripcion
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN asignacion_materia am ON a.id_asignacion = am.id_asignacion
JOIN paralelo p ON am.id_paralelo = p.id_paralelo
JOIN grado g ON p.id_grado = g.id_grado
JOIN materia m ON am.id_materia = m.id_materia
GROUP BY g.nombre, e.nombre_completo, m.nombre
ORDER BY total_faltas_computadas DESC, e.nombre_completo;

-- Q13. Carga horaria y materias asignadas a cada docente (LEFT JOIN para ver docentes sin carga aún)
SELECT
    d.nombre_completo AS docente,
    COALESCE(d.especialidad, 'General') AS especialidad,
    COUNT(am.id_asignacion) AS cursos_asignados,
    COALESCE(SUM(am.horas_semanales), 0) AS total_horas_semanales,
    COALESCE(STRING_AGG(m.nombre || ' (' || g.nombre || ')', ', '), 'Sin asignación en 2026') AS detalle_carga
FROM docente d
LEFT JOIN asignacion_materia am ON d.id_docente = am.id_docente
LEFT JOIN materia m ON am.id_materia = m.id_materia
LEFT JOIN paralelo p ON am.id_paralelo = p.id_paralelo
LEFT JOIN grado g ON p.id_grado = g.id_grado
GROUP BY d.id_docente, d.nombre_completo, d.especialidad
ORDER BY total_horas_semanales DESC, d.nombre_completo;

-- Q14. Estudiantes que aún no tienen ninguna calificación registrada en el 3er Trimestre (LEFT JOIN + IS NULL)
SELECT
    e.nombre_completo AS estudiante,
    g.nombre AS curso
FROM inscripcion i
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN paralelo p ON i.id_paralelo = p.id_paralelo
JOIN grado g ON p.id_grado = g.id_grado
LEFT JOIN calificacion cal
    ON i.id_inscripcion = cal.id_inscripcion
    AND cal.id_periodo = 3
WHERE i.estado = 'Activo'
  AND cal.id_calificacion IS NULL
ORDER BY g.numero_orden, e.nombre_completo;

-- Q15. Resumen ejecutivo por nivel educativo (Subconsultas derivadas en FROM para evitar duplicar filas)
SELECT
    n.nombre AS nivel,
    est.total_alumnos_activos,
    COALESCE(fin.recaudado_bs, 0.00) AS total_recaudado_bs,
    COALESCE(fin.por_cobrar_bs, 0.00) AS saldo_por_cobrar_bs
FROM nivel n
LEFT JOIN (
    SELECT g.id_nivel, COUNT(i.id_inscripcion) AS total_alumnos_activos
    FROM inscripcion i
    JOIN paralelo p ON i.id_paralelo = p.id_paralelo
    JOIN grado g ON p.id_grado = g.id_grado
    WHERE i.estado IN ('Activo', 'Oyente')
    GROUP BY g.id_nivel
) est ON n.id_nivel = est.id_nivel
LEFT JOIN (
    SELECT g.id_nivel,
           SUM(c.monto_final - c.saldo_pendiente) AS recaudado_bs,
           SUM(c.saldo_pendiente) AS por_cobrar_bs
    FROM cargo_estudiante c
    JOIN inscripcion i ON c.id_inscripcion = i.id_inscripcion
    JOIN paralelo p ON i.id_paralelo = p.id_paralelo
    JOIN grado g ON p.id_grado = g.id_grado
    WHERE c.estado <> 'No_Exigible'
    GROUP BY g.id_nivel
) fin ON n.id_nivel = fin.id_nivel
ORDER BY n.id_nivel;