-- ============================================================================
-- PROYECTO: Base de Datos - Colegio Fielding Bolivia
-- ARCHIVO:  06_operaciones_vistas.sql (3 Operaciones Transaccionales y 3 Vistas)
-- ============================================================================

-- ============================================================================
-- PARTE A: 3 OPERACIONES COMPLETAS DEL NEGOCIO (TRANSACCIONES)
-- ============================================================================

-- OPERACIÓN 1: Cobro en caja de mensualidad pendiente (Laila Astete - Noviembre, id_cargo = 3)
BEGIN;
    INSERT INTO recibo (numero_recibo, id_tutor, id_usuario, fecha_emision, metodo_pago, total_recibo, observacion)
    VALUES ('REC-2026-0005', 16, 1, CURRENT_TIMESTAMP, 'QR', 758.40, 'Cancelación mensualidad noviembre Laila Astete');

    INSERT INTO detalle_recibo (id_recibo, id_cargo, monto_abonado)
    VALUES (currval(pg_get_serial_sequence('recibo', 'id_recibo')), 3, 758.40);

    UPDATE cargo_estudiante
    SET saldo_pendiente = 0.00,
        estado = 'Pagado'
    WHERE id_cargo = 3;
COMMIT;

-- OPERACIÓN 2: Carga de nota del 3er Trimestre y cierre oficial del periodo por Dirección (RN10)
BEGIN;
    INSERT INTO calificacion (id_inscripcion, id_asignacion, id_periodo, nota_ser, nota_saber, nota_hacer, nota_decidir, nota_autoevaluacion, nota_trimestral, tuvo_recuperacion)
    VALUES (15, 1, 3, 5.00, 41.00, 38.00, 5.00, 5.00, 94.00, FALSE);

    UPDATE periodo
    SET estado = 'Cerrado'
    WHERE id_periodo = 3;
COMMIT;

-- OPERACIÓN 3: Registro de asistencia diaria de una clase y verificación inmediata
BEGIN;
    INSERT INTO asistencia (id_inscripcion, id_asignacion, fecha, estado, observacion) VALUES
    (15, 1, '2026-03-11', 'Presente', NULL),
    (16, 1, '2026-03-11', 'Presente', NULL);
COMMIT;

-- ============================================================================
-- PARTE B: 3 VISTAS (VIEWS) PARA REPORTES DE DIRECCIÓN Y SECRETARÍA
-- ============================================================================

-- VISTA 1: Estado de cuenta financiero por estudiante
CREATE OR REPLACE VIEW vw_estado_cuenta_estudiantes AS
SELECT
    i.id_inscripcion,
    e.nombre_completo AS estudiante,
    n.nombre AS nivel,
    g.nombre AS curso,
    t.nombre_completo AS tutor,
    COALESCE(t.telefono, 'S/N') AS telefono_tutor,
    i.estado AS estado_inscripcion,
    COALESCE(SUM(c.monto_final) FILTER (WHERE c.estado <> 'No_Exigible'), 0.00) AS total_exigible_bs,
    COALESCE(SUM(c.monto_final - c.saldo_pendiente) FILTER (WHERE c.estado <> 'No_Exigible'), 0.00) AS total_pagado_bs,
    COALESCE(SUM(c.saldo_pendiente) FILTER (WHERE c.estado <> 'No_Exigible'), 0.00) AS saldo_pendiente_bs
FROM inscripcion i
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN tutor t ON e.id_tutor = t.id_tutor
JOIN paralelo p ON i.id_paralelo = p.id_paralelo
JOIN grado g ON p.id_grado = g.id_grado
JOIN nivel n ON g.id_nivel = n.id_nivel
LEFT JOIN cargo_estudiante c ON i.id_inscripcion = c.id_inscripcion
GROUP BY i.id_inscripcion, e.nombre_completo, n.nombre, g.nombre, t.nombre_completo, t.telefono, i.estado;

-- VISTA 2: Boletín académico trimestral consolidado
CREATE OR REPLACE VIEW vw_boletin_trimestral AS
SELECT
    per.nombre AS trimestre,
    per.estado AS estado_periodo,
    n.nombre AS nivel,
    g.nombre AS curso,
    e.nombre_completo AS estudiante,
    m.nombre AS materia,
    d.nombre_completo AS docente,
    cal.nota_ser,
    cal.nota_saber,
    cal.nota_hacer,
    cal.nota_decidir,
    cal.nota_autoevaluacion,
    cal.nota_trimestral,
    cal.valoracion_literal,
    CASE
        WHEN cal.valoracion_literal IS NOT NULL THEN cal.valoracion_literal
        WHEN cal.nota_trimestral >= 51 THEN 'APROBADO'
        ELSE 'REPROBADO'
    END AS resultado
FROM calificacion cal
JOIN inscripcion i ON cal.id_inscripcion = i.id_inscripcion
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN periodo per ON cal.id_periodo = per.id_periodo
JOIN asignacion_materia am ON cal.id_asignacion = am.id_asignacion
JOIN paralelo p ON am.id_paralelo = p.id_paralelo
JOIN grado g ON p.id_grado = g.id_grado
JOIN nivel n ON g.id_nivel = n.id_nivel
JOIN materia m ON am.id_materia = m.id_materia
JOIN docente d ON am.id_docente = d.id_docente;

-- VISTA 3: Resumen de asistencia y faltas equivalentes por atrasos (3 atrasos = 1 falta)
CREATE OR REPLACE VIEW vw_resumen_asistencia_materia AS
SELECT
    g.nombre AS curso,
    e.nombre_completo AS estudiante,
    m.nombre AS materia,
    COUNT(*) FILTER (WHERE a.estado = 'Presente') AS presentes,
    COUNT(*) FILTER (WHERE a.estado = 'Licencia') AS licencias,
    COUNT(*) FILTER (WHERE a.estado = 'Falta') AS faltas,
    COUNT(*) FILTER (WHERE a.estado = 'Atraso') AS atrasos,
    (COUNT(*) FILTER (WHERE a.estado = 'Falta') + (COUNT(*) FILTER (WHERE a.estado = 'Atraso') / 3)) AS faltas_totales_computadas
FROM asistencia a
JOIN inscripcion i ON a.id_inscripcion = i.id_inscripcion
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN asignacion_materia am ON a.id_asignacion = am.id_asignacion
JOIN paralelo p ON am.id_paralelo = p.id_paralelo
JOIN grado g ON p.id_grado = g.id_grado
JOIN materia m ON am.id_materia = m.id_materia
GROUP BY g.nombre, e.nombre_completo, m.nombre;

-- Prueba rápida de las 3 vistas:
SELECT * FROM vw_estado_cuenta_estudiantes ORDER BY saldo_pendiente_bs DESC;
SELECT * FROM vw_boletin_trimestral;
SELECT * FROM vw_resumen_asistencia_materia;