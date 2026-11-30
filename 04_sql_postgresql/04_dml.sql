-- ============================================================================
-- PROYECTO: Base de Datos - Colegio Fielding Bolivia
-- ARCHIVO:  04_dml.sql (Pruebas de INSERT, UPDATE y DELETE con SELECT antes/después)
-- ============================================================================

-- ============================================================================
-- PRUEBA 1 (INSERT): Inscripción de un 3er hermano (Descuento 50% según RN03)
-- ============================================================================
-- 1A. ANTES: Ver hijos actuales de la tutora Marcela Campos (id_tutor = 2)
SELECT e.id_estudiante, e.nombre_completo, i.orden_hermano, i.porcentaje_descuento, i.estado
FROM estudiante e
LEFT JOIN inscripcion i ON e.id_estudiante = i.id_estudiante
WHERE e.id_tutor = 2;

-- 1B. OPERACIÓN INSERT: Registrar 3er hijo e inscribirlo en 1ro Primaria (id_paralelo = 3)
INSERT INTO estudiante (id_tutor, nombre_completo, genero, fecha_nacimiento, lugar_nacimiento, direccion_actual, ci, rude)
VALUES (2, 'SOTAR CAMPOS MATEO', 'M', '2019-11-10', 'Sucre', 'CLL. GUAYANAS NRO 8 Z- COBOLDE', '17200999 CH', '80980002202699');

INSERT INTO inscripcion (id_estudiante, id_paralelo, id_gestion, fecha_inscripcion, mes_inicio, orden_hermano, porcentaje_descuento, estado)
VALUES (
    (SELECT id_estudiante FROM estudiante WHERE ci = '17200999 CH'),
    3, 1, '2026-02-02', 2, 3, 50.00, 'Activo'
);

-- 1C. DESPUÉS: Verificar el nuevo registro y su descuento del 50%
SELECT e.id_estudiante, e.nombre_completo, i.orden_hermano, i.porcentaje_descuento, i.estado
FROM estudiante e
JOIN inscripcion i ON e.id_estudiante = i.id_estudiante
WHERE e.id_tutor = 2;

-- ============================================================================
-- PRUEBA 2 (UPDATE): Retiro de estudiante y congelamiento de cuotas futuras (RN05)
-- ============================================================================
-- 2A. ANTES: Estado de inscripción y cargos de Andre Sotar (id_inscripcion = 3)
SELECT i.id_inscripcion, e.nombre_completo, i.estado AS estado_inscripcion,
       c.id_cargo, c.mes_numero, c.saldo_pendiente, c.estado AS estado_cargo
FROM inscripcion i
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN cargo_estudiante c ON i.id_inscripcion = c.id_inscripcion
WHERE i.id_inscripcion = 3;

-- 2B. OPERACIÓN UPDATE: Registrar retiro en abril y congelar cargos pendientes futuros
UPDATE inscripcion
SET estado = 'Retirado',
    fecha_retiro = '2026-04-15'
WHERE id_inscripcion = 3;

UPDATE cargo_estudiante
SET estado = 'No_Exigible'
WHERE id_inscripcion = 3
  AND estado IN ('Pendiente', 'Parcial', 'Atrasado');

-- 2C. DESPUÉS: Verificar que el historial pagado sigue intacto y el saldo quedó congelado
SELECT i.id_inscripcion, e.nombre_completo, i.estado AS estado_inscripcion, i.fecha_retiro,
       c.id_cargo, c.mes_numero, c.saldo_pendiente, c.estado AS estado_cargo
FROM inscripcion i
JOIN estudiante e ON i.id_estudiante = e.id_estudiante
JOIN cargo_estudiante c ON i.id_inscripcion = c.id_inscripcion
WHERE i.id_inscripcion = 3;

-- ============================================================================
-- PRUEBA 3 (DELETE): Eliminación controlada de un registro de asistencia erróneo
-- ============================================================================
-- Insertamos primero un registro equivocado de prueba
INSERT INTO asistencia (id_inscripcion, id_asignacion, fecha, estado, observacion)
VALUES (15, 1, '2026-03-30', 'Falta', 'Registro cargado por error de fecha');

-- 3A. ANTES: Ver el registro cargado por error
SELECT * FROM asistencia WHERE id_inscripcion = 15 AND fecha = '2026-03-30';

-- 3B. OPERACIÓN DELETE: Eliminar únicamente esa fila errónea
DELETE FROM asistencia
WHERE id_inscripcion = 15 AND fecha = '2026-03-30';

-- 3C. DESPUÉS: Confirmar que ya no existe (0 filas)
SELECT * FROM asistencia WHERE id_inscripcion = 15 AND fecha = '2026-03-30';