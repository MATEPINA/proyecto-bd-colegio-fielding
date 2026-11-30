-- ============================================================================
-- PROYECTO: Base de Datos - Colegio Fielding Bolivia
-- ARCHIVO:  05_integridad.sql (5 Pruebas de Rechazo por Restricciones SQL)
-- ============================================================================

-- INTENTO 1 (Violación de CHECK de rango): Nota trimestral fuera de escala (120 > 100)
-- Resultado esperado: ERROR: new row for relation "calificacion" violates check constraint
INSERT INTO calificacion (id_inscripcion, id_asignacion, id_periodo, nota_ser, nota_saber, nota_hacer, nota_decidir, nota_autoevaluacion, nota_trimestral)
VALUES (15, 1, 3, 5.00, 45.00, 40.00, 10.00, 5.00, 120.00);

-- INTENTO 2 (Violación de UNIQUE compuesto): Inscribir dos veces al mismo alumno en la Gestión 2026
-- Resultado esperado: ERROR: duplicate key value violates unique constraint "inscripcion_id_estudiante_id_gestion_key"
INSERT INTO inscripcion (id_estudiante, id_paralelo, id_gestion, fecha_inscripcion, mes_inicio, orden_hermano, porcentaje_descuento, estado)
VALUES (1, 1, 1, '2026-02-10', 2, 1, 0.00, 'Activo');

-- INTENTO 3 (Violación de FOREIGN KEY): Crear un cargo financiero para una inscripción inexistente (9999)
-- Resultado esperado: ERROR: insert or update on table "cargo_estudiante" violates foreign key constraint
INSERT INTO cargo_estudiante (id_inscripcion, id_concepto, mes_numero, fecha_vencimiento, monto_base, monto_final, saldo_pendiente, estado)
VALUES (9999, 2, 4, '2026-04-10', 790.00, 790.00, 790.00, 'Pendiente');

-- INTENTO 4 (Violación de CHECK de dominio y monto): Recibo con monto negativo y método inválido
-- Resultado esperado: ERROR: new row for relation "recibo" violates check constraint
INSERT INTO recibo (numero_recibo, id_tutor, id_usuario, metodo_pago, total_recibo)
VALUES ('REC-2026-9999', 1, 1, 'Cheque_Sin_Fondos', -150.00);

-- INTENTO 5 (Violación de CHECK entre columnas): Saldo pendiente mayor al monto final del cargo
-- Resultado esperado: ERROR: new row for relation "cargo_estudiante" violates check constraint
INSERT INTO cargo_estudiante (id_inscripcion, id_concepto, mes_numero, fecha_vencimiento, monto_base, descuento_hermano, descuento_anticipado, monto_final, saldo_pendiente, estado)
VALUES (15, 2, 4, '2026-04-10', 790.00, 0.00, 0.00, 790.00, 900.00, 'Pendiente');