-- ============================================================================
-- PROYECTO: Base de Datos - Colegio Fielding Bolivia
-- ARCHIVO:  02_datos.sql (Poblado con datos reales de Filiación, Cobros y Notas)
-- ============================================================================

BEGIN;

-- ============================================================================
-- 1. USUARIOS DEL SISTEMA (Secretaría/Caja, Dirección y Docentes)
-- ============================================================================
INSERT INTO usuario (nombre_completo, username, password_hash, rol) VALUES
('Lic. Andrea Alcons', 'andrea.alcons', 'hash_secretaria_2026', 'Secretaria_Caja'),
('Director Fielding Bolivia', 'direccion.fielding', 'hash_direccion_2026', 'Direccion'),
('Rocio Jhessica Calvimontes Campos', 'rocio.calvimontes', 'hash_doc_01', 'Docente'),
('Ruben Arteaga Sierra', 'ruben.arteaga', 'hash_doc_02', 'Docente'),
('Sabrina Micaela Torres', 'sabrina.torres', 'hash_doc_03', 'Docente'),
('Saul Flores', 'saul.flores', 'hash_doc_04', 'Docente');

-- ============================================================================
-- 2. GESTIÓN ESCOLAR 2026, NIVELES, GRADOS, PARALELOS Y TARIFAS OFICIALES
-- ============================================================================
INSERT INTO gestion (anio, dia_vencimiento, estado) VALUES
(2026, 10, 'Activa');

INSERT INTO nivel (nombre) VALUES
('Inicial'),    -- id_nivel = 1
('Primaria'),   -- id_nivel = 2
('Secundaria'); -- id_nivel = 3

INSERT INTO grado (id_nivel, nombre, numero_orden) VALUES
-- Inicial (id_grado 1..2)
(1, '1ra Sección Inicial', 1),
(1, '2da Sección Inicial', 2),
-- Primaria (id_grado 3..8)
(2, '1ro Primaria', 1),
(2, '2do Primaria', 2),
(2, '3ro Primaria', 3),
(2, '4to Primaria', 4),
(2, '5to Primaria', 5),
(2, '6to Primaria', 6),
-- Secundaria (id_grado 9..14)
(3, '1ro Secundaria', 1),
(3, '2do Secundaria', 2),
(3, '3ro Secundaria', 3),
(3, '4to Secundaria', 4),
(3, '5to Secundaria', 5),
(3, '6to Secundaria', 6);

-- Un paralelo único ('U') por cada uno de los 14 grados en la Gestión 2026 (id_paralelo 1..14)
INSERT INTO paralelo (id_grado, id_gestion, letra, cupo_maximo)
SELECT id_grado, 1, 'U', 40
FROM grado
ORDER BY id_grado;

-- Tarifas oficiales vigentes 2026
INSERT INTO tarifa_nivel (id_nivel, id_gestion, costo_matricula, costo_mensualidad) VALUES
(1, 1, 550.00, 550.00), -- Inicial
(2, 1, 720.00, 720.00), -- Primaria
(3, 1, 790.00, 790.00); -- Secundaria

-- ============================================================================
-- 3. TUTORES REALES (Padrón de Filiación Fielding)
-- ============================================================================
INSERT INTO tutor (nombre_completo, parentesco, ci, telefono) VALUES
('ANALY ROMINA MACIAS', 'Madre', NULL, '75771757 / 78685862'),            -- 1
('MARCELA CAMPOS', 'Madre', NULL, '77111709-77111708'),                   -- 2 (2 hijos en Inicial)
('VIANKA ANDREA ROJAS GONSZALES', 'Madre', NULL, '61906931 / 68641629'),  -- 3
('MARIELA VARGAS', 'Madre', NULL, '70313875'),                            -- 4
('SOLEDAD ALBORNOZ', 'Madre', NULL, '73405454'),                          -- 5
('JHENY ZEBALLOS CHAVEZ', 'Madre', NULL, '77123819'),                     -- 6 (2 hijos en Primaria)
('ROCIO CALVIMONTES', 'Madre', NULL, '72882192'),                         -- 7
('BEATRIZ CUEVAS', 'Madre', NULL, '65271118'),                            -- 8 (2 hijos en Primaria)
('MARIO ACEITUNO', 'Padre', NULL, '67628899'),                            -- 9 (2 hijos: Prim y Sec)
('PAOLA ALIAGA', 'Madre', NULL, '74455071'),                              -- 10
('ALVARADO OSCAR', 'Padre', NULL, '70337489'),                            -- 11
('CESAR APARCIO', 'Padre', NULL, NULL),                                   -- 12 (2 hijos: 1 retirada, 1 activo)
('CLAUDIA SUYO', 'Madre', NULL, '73411982'),                              -- 13 (2 hijos: 1 retirado, 1 activo)
('SORAYA ZARATE', 'Madre', NULL, '72851121'),                             -- 14 (2 hijos: 1 retirado, 1 activo)
('VLADIMIR ARANCIBIA', 'Padre', NULL, '74414493'),                        -- 15 (2 hijos en Secundaria)
('ANNDREA MEEDINA', 'Madre', NULL, '72876713'),                           -- 16 (Madre de Laila Astete - Recibo real)
('CLEIDER ZEBALLOS ORTIZ', 'Madre', NULL, '70325009'),                    -- 17 (2 hijos: 6to Prim y 6to Sec)
('FAMILIA CORREA SORIA', 'Tutor', NULL, '70321116');                      -- 18 (Alumno Oyente)

-- ============================================================================
-- 4. ESTUDIANTES REALES (Muestra representativa de los 3 niveles)
-- ============================================================================
INSERT INTO estudiante (id_tutor, nombre_completo, genero, fecha_nacimiento, lugar_nacimiento, direccion_actual, ci, rude) VALUES
-- Inicial (1ra y 2da Sección)
(1,  'ARAUJO MACIAS LOGAN SEBASTIAN', 'M', '2022-04-30', 'Sucre', 'AV. DEL MAESTRO NRO 485 Z- ESTADIO PATRIA', '17193934 CH', '80980001202601'), -- 1
(2,  'SOTAR CAMPOS CALEB', 'M', '2022-06-09', 'Sucre', 'CLL. GUAYANAS NRO 8 Z- COBOLDE', '17187297 CH', '80980001202602'),                        -- 2 (Hermano 1)
(2,  'SOTAR CAMPOS ANDRE', 'M', '2020-09-24', 'Sucre', 'CLL. GUAYANAS NRO 8 C/ COBOLDE', '16500553 CH', '80980001202603'),                        -- 3 (Hermano 2 -> 10%)
(3,  'VERGARA ROJAS LEVI SEBASTIAN', 'M', '2021-11-29', 'Sucre', 'LIMA PAMPA NRO 96', '17091754 CH', '80980001202604'),                           -- 4
(4,  'CAMPOS VARGAS FELIPE VALENTIN', 'M', '2020-07-16', 'Sucre', 'CLL. MANUEL MELEAN NRO 220 - B. BANCARIO', '16468351 CH', '80980001202605'),    -- 5
(5,  'MALLCU ALBORNOZ SOLEDAD', 'F', '2020-09-07', 'Sucre', 'Z/ LAJASTAMBO', '16489494 CH', '80980001202606'),                                    -- 6

-- Primaria
(6,  'AMACHUY ZEBALLOS PEDRO ZURIEL', 'M', '2020-03-03', 'Chuquisaca', 'URCULLO N°101', '16401907 CH', '80980002202601'),                         -- 7 (Hermano 1)
(6,  'AMACHUY ZEBALLOS KEYLA KATHERIN', 'F', '2016-11-16', 'Chuquisaca', 'C/ URCULLO NRO 101', '15159498 CH', '80980002202602'),                  -- 8 (Hermano 2 -> 10%)
(7,  'BUSTILLOS CALVIMONTES ARANTZA SOPHIA', 'F', '2019-08-26', 'Chuquisaca', 'CALLE MACHARETI N°32', '16099445 CH', '80980002202603'),           -- 9
(18, 'CORREA SORIA SALVADOR JHAIR', 'M', NULL, 'Chuquisaca', 'SUCRE', NULL, '80980002202604'),                                                    -- 10 (Oyente)
(8,  'GONZALES CUEVAS ALISSON', 'F', '2018-12-17', 'Chuquisaca', 'CALLE CUBA N 36 B/ PETROLERO', '15542112 CH', '80980002202605'),               -- 11 (Hermano 1)
(8,  'GONZALES CUEVAS ARIANA', 'F', '2015-08-26', 'Chuquisaca', 'C. CUBA NRO 36 Z. PETROLERO', '15296819-CH', '80980002202606'),                  -- 12 (Hermano 2 -> 10%)
(9,  'ACEITUNO ROSADO ALLISON XARIA', 'F', '2015-07-20', 'Chuquisaca', 'B/20 DE MARZO Z/ AZARI', '14364984-CH', '80980002202607'),                -- 13 (Hermano 1)
(17, 'CHOQUE ZEBALLOS FRANKLIN', 'M', '2014-12-11', 'Chuquisaca', 'CLL 1001 NRO. H-9', '14493367 CH', '80980002202608'),                          -- 14 (Hermano 1)

-- Secundaria
(10, 'ALIAGA RAMOS YUSUF ADEL', 'M', '2013-08-19', 'La Paz', 'C/ ADOLFO COSTA DURELS NRO 134', '13248976 LP', '80980003202601'),                  -- 15
(11, 'ALVARADO AZAD SAMIR', 'M', '2014-05-08', 'Chuquisaca', 'AV. CANADA- EDIF. LAS TORRES', '14365286 CH', '80980003202602'),                    -- 16
(12, 'APARICIO MIRANDA CARLA FABIOLA', 'F', '2014-04-17', 'Santa Cruz', 'RESD. EN SAN JOSE DE CH', '14286734 SCR', '80980003202603'),             -- 17 (Retirada)
(12, 'APARICIO MIRANDA CESAR SEBASTIAN', 'M', '2009-07-03', 'Chuquisaca', 'B- VILLA FATIMA - SAN JOSE', '10336938 CH', '80980003202604'),         -- 18 (Activo)
(13, 'BALDERRAMA SUYO BRANDI', 'M', '2013-11-28', 'Chuquisaca', 'CLL. JUNIN NRO 474 Z/ CENTRAL', '13121689 CH', '80980003202605'),                -- 19 (Retirado)
(13, 'BALDERRAMA SUYO GEISER PABLO', 'M', '2011-01-19', 'Chuquisaca', 'CLL. JUNIN NRO 474 Z. CENTRAL', '10412310 CH', '80980003202606'),          -- 20 (Activo)
(9,  'ACEITUNO ROSADO DIEGO MATIAS', 'M', '2013-06-22', 'Chuquisaca', 'B/20 DE MARZO Z/ AZARI', '14404036', '80980003202607'),                    -- 21 (Hermano 2 -> 10%)
(14, 'AMPUERO ZARATE JOSE THIAGO', 'M', '2012-03-21', 'Chuquisaca', 'CLL/ DEMETRIO CANELAS', '14105026', '80980003202608'),                       -- 22 (Retirado)
(14, 'AMPUERO ZARATE ALEJANDRO', 'M', '2010-08-20', 'Chuquisaca', 'CLL. DEMETRI CANELAS', '14104934 CH', '80980003202609'),                       -- 23 (Activo)
(15, 'ARANCIBIA HERRERA ALEJANDRO', 'M', '2013-01-28', 'Chuquisaca', 'BARRIO PATACON', '15489590', '80980003202610'),                             -- 24 (Hermano 1)
(15, 'ARANCIBIA HERRERA DIEGO DAVID', 'M', '2011-05-14', 'Chuquisaca', 'BARRIO PATACON', '15489608 CH', '80980003202611'),                        -- 25 (Hermano 2 -> 10%)
(16, 'ASTETE MEDINA LAILA MURIEL', 'F', '2010-09-09', 'Chuquisaca', 'CLL. CALVO NRO 530 Z- CENTRAL', '13091815 CH', '80980003202612'),           -- 26 (Recibo real Bs 758.40)
(17, 'CHOQUE ZEBALLOS HECTOR DIEGO', 'M', '2009-01-23', 'Chuquisaca', 'CLL. LIBERTAD NRO 1', '13721639 CH', '80980003202613');                    -- 27 (Hermano 2 -> 10%)

-- ============================================================================
-- 5. INSCRIPCIONES GESTIÓN 2026 (id_inscripcion 1..27)
-- ============================================================================
INSERT INTO inscripcion (id_estudiante, id_paralelo, id_gestion, fecha_inscripcion, mes_inicio, orden_hermano, porcentaje_descuento, estado, fecha_retiro) VALUES
(1,  1,  1, '2026-01-20', 2, 1, 0.00,  'Activo',   NULL),
(2,  1,  1, '2026-01-21', 2, 1, 0.00,  'Activo',   NULL),
(3,  2,  1, '2026-01-21', 2, 2, 10.00, 'Activo',   NULL),
(4,  1,  1, '2026-01-22', 2, 1, 0.00,  'Activo',   NULL),
(5,  2,  1, '2026-01-22', 2, 1, 0.00,  'Activo',   NULL),
(6,  2,  1, '2026-01-23', 2, 1, 0.00,  'Activo',   NULL),
(7,  3,  1, '2026-01-24', 2, 1, 0.00,  'Activo',   NULL),
(8,  6,  1, '2026-01-24', 2, 2, 10.00, 'Activo',   NULL),
(9,  3,  1, '2026-01-25', 2, 1, 0.00,  'Activo',   NULL),
(10, 3,  1, '2026-03-02', 3, 1, 0.00,  'Oyente',   NULL),
(11, 4,  1, '2026-01-26', 2, 1, 0.00,  'Activo',   NULL),
(12, 7,  1, '2026-01-26', 2, 2, 10.00, 'Activo',   NULL),
(13, 7,  1, '2026-01-27', 2, 1, 0.00,  'Activo',   NULL),
(14, 8,  1, '2026-01-27', 2, 1, 0.00,  'Activo',   NULL),
(15, 9,  1, '2026-01-28', 2, 1, 0.00,  'Activo',   NULL),
(16, 9,  1, '2026-01-28', 2, 1, 0.00,  'Activo',   NULL),
(17, 9,  1, '2026-01-28', 2, 1, 0.00,  'Retirado', '2026-05-15'), -- Retirada en mayo
(18, 13, 1, '2026-01-28', 2, 1, 0.00,  'Activo',   NULL),
(19, 9,  1, '2026-01-29', 2, 1, 0.00,  'Retirado', '2026-06-10'), -- Retirado en junio
(20, 13, 1, '2026-01-29', 2, 1, 0.00,  'Activo',   NULL),
(21, 10, 1, '2026-01-27', 2, 2, 10.00, 'Activo',   NULL),
(22, 10, 1, '2026-01-30', 2, 1, 0.00,  'Retirado', '2026-04-20'), -- Retirado en abril
(23, 12, 1, '2026-01-30', 2, 1, 0.00,  'Activo',   NULL),
(24, 10, 1, '2026-01-30', 2, 1, 0.00,  'Activo',   NULL),
(25, 11, 1, '2026-01-30', 2, 2, 10.00, 'Activo',   NULL),
(26, 12, 1, '2026-01-31', 2, 1, 4.00,  'Activo',   NULL),         -- Descuento especial 4% (Bs 758.40)
(27, 14, 1, '2026-01-27', 2, 2, 10.00, 'Activo',   NULL);

-- ============================================================================
-- 6. CATÁLOGO DE CONCEPTOS DE COBRO Y CARGOS REALES
-- ============================================================================
INSERT INTO concepto_cobro (nombre, tipo_concepto, monto_referencial) VALUES
('Matrícula Anual', 'Matricula', 0.00),           -- id_concepto = 1
('Mensualidad Escolar', 'Mensualidad', 0.00),    -- id_concepto = 2
('Agenda Escolar', 'Extra', 50.00),              -- id_concepto = 3
('Seguro Médico Estudiantil', 'Extra', 80.00),   -- id_concepto = 4
('Certificado de Estudios', 'Extra', 30.00);     -- id_concepto = 5

-- Cargos reales representativos (Matrículas, Mensualidades con descuento hermanos, Retiros y caso Laila Astete)
INSERT INTO cargo_estudiante (id_inscripcion, id_concepto, mes_numero, fecha_vencimiento, monto_base, descuento_hermano, descuento_anticipado, monto_final, saldo_pendiente, estado) VALUES
-- Caso 1: Laila Muriel Astete Medina (id_inscripcion = 26, 4to Sec, Tarifa Bs 790)
(26, 1, NULL, '2026-02-10', 790.00, 0.00,  0.00, 790.00, 0.00,   'Pagado'),   -- id_cargo = 1 (Matrícula)
(26, 2, 10,   '2026-10-10', 790.00, 31.60, 0.00, 758.40, 0.00,   'Pagado'),   -- id_cargo = 2 (Octubre pagado Bs 758.40 según recibo físico)
(26, 2, 11,   '2026-11-10', 790.00, 31.60, 0.00, 758.40, 758.40, 'Atrasado'), -- id_cargo = 3 (Noviembre pendiente)

-- Caso 2: Hermanos Sotar Campos (Inicial Bs 550; Caleb 0%, Andre 10% = Bs 495)
(2,  1, NULL, '2026-02-10', 550.00, 0.00,  0.00, 550.00, 0.00,   'Pagado'),   -- id_cargo = 4
(2,  2, 2,    '2026-02-10', 550.00, 0.00,  0.00, 550.00, 0.00,   'Pagado'),   -- id_cargo = 5
(3,  1, NULL, '2026-02-10', 550.00, 0.00,  0.00, 550.00, 0.00,   'Pagado'),   -- id_cargo = 6
(3,  2, 2,    '2026-02-10', 550.00, 55.00, 0.00, 495.00, 0.00,   'Pagado'),   -- id_cargo = 7
(3,  2, 3,    '2026-03-10', 550.00, 55.00, 0.00, 495.00, 245.00, 'Parcial'),  -- id_cargo = 8 (Abonó Bs 250)

-- Caso 3: Hermanos Amachuy Zeballos (Primaria Bs 720; Pedro 0%, Keyla 10% = Bs 648)
(7,  1, NULL, '2026-02-10', 720.00, 0.00,  0.00, 720.00, 0.00,   'Pagado'),   -- id_cargo = 9
(7,  2, 2,    '2026-02-10', 720.00, 0.00,  0.00, 720.00, 0.00,   'Pagado'),   -- id_cargo = 10
(8,  2, 2,    '2026-02-10', 720.00, 72.00, 0.00, 648.00, 0.00,   'Pagado'),   -- id_cargo = 11
(8,  3, NULL, '2026-02-15', 50.00,  0.00,  0.00, 50.00,  0.00,   'Pagado'),   -- id_cargo = 12 (Agenda Escolar)

-- Caso 4: Estudiante Retirada (Carla Fabiola Aparicio, id_inscripcion = 17, retirada en mayo)
(17, 1, NULL, '2026-02-10', 790.00, 0.00,  0.00, 790.00, 0.00,   'Pagado'),      -- id_cargo = 13
(17, 2, 5,    '2026-05-10', 790.00, 0.00,  0.00, 790.00, 790.00, 'Atrasado'),    -- id_cargo = 14 (Último mes asistido)
(17, 2, 6,    '2026-06-10', 790.00, 0.00,  0.00, 790.00, 790.00, 'No_Exigible'), -- id_cargo = 15 (Congelado por retiro)
(17, 2, 7,    '2026-07-10', 790.00, 0.00,  0.00, 790.00, 790.00, 'No_Exigible'); -- id_cargo = 16 (Congelado por retiro)

-- ============================================================================
-- 7. RECIBOS Y DETALLE DE PAGOS (Incluyendo evidencia real BNB)
-- ============================================================================
INSERT INTO recibo (numero_recibo, id_tutor, id_usuario, fecha_emision, metodo_pago, total_recibo, observacion) VALUES
('REC-2026-0001', 16, 1, '2026-11-24 08:51:32', 'Transferencia', 758.40, 'Mensualidad Octubre Laila Astete - Transferencia BNB a Bisa Nro 4P51627722'),
('REC-2026-0002', 2,  1, '2026-02-05 10:15:00', 'Efectivo',      1045.00, 'Pago mensualidad febrero hermanos Sotar Campos (Caleb + Andre)'),
('REC-2026-0003', 2,  1, '2026-03-08 11:30:00', 'QR',            250.00, 'Abono parcial mensualidad marzo Andre Sotar'),
('REC-2026-0004', 6,  1, '2026-02-07 09:40:00', 'Efectivo',      1418.00, 'Mensualidad febrero hermanos Amachuy Zeballos + Agenda Escolar');

INSERT INTO detalle_recibo (id_recibo, id_cargo, monto_abonado) VALUES
(1, 2,  758.40), -- Recibo real Laila Astete
(2, 5,  550.00), -- Caleb febrero
(2, 7,  495.00), -- Andre febrero (con 10% desc)
(3, 8,  250.00), -- Abono parcial Andre marzo
(4, 10, 720.00), -- Pedro febrero
(4, 11, 648.00), -- Keyla febrero (con 10% desc)
(4, 12, 50.00);  -- Agenda escolar

-- ============================================================================
-- 8. MÓDULO ACADÉMICO: PERIODOS, LOS 12 DOCENTES REALES Y MATERIAS
-- ============================================================================
INSERT INTO periodo (id_gestion, nombre, numero_periodo, fecha_inicio, fecha_fin, estado) VALUES
(1, '1er Trimestre', 1, '2026-02-02', '2026-05-08', 'Cerrado'),
(1, '2do Trimestre', 2, '2026-05-11', '2026-08-21', 'Cerrado'),
(1, '3er Trimestre', 3, '2026-08-24', '2026-11-30', 'Abierto');

-- Los 12 docentes reales extraídos de las carpetas del colegio
INSERT INTO docente (id_usuario, nombre_completo, ci, telefono, especialidad) VALUES
(3,    'Rocio Jhessica Calvimontes Campos', NULL, NULL, 'Matemática y Álgebra'),       -- id_docente = 1
(4,    'Ruben Arteaga Sierra',              NULL, NULL, 'Robótica y Tecnología'),      -- id_docente = 2
(5,    'Sabrina Micaela Torres',            NULL, NULL, 'Comunicación y Lenguajes'),   -- id_docente = 3
(6,    'Saul Flores',                       NULL, NULL, 'Ciencias Naturales / Física'),-- id_docente = 4
(NULL, 'Sebastian Caballero',               NULL, NULL, 'Ciencias Sociales'),          -- id_docente = 5
(NULL, 'Senit Ariane Salinas Sandi',        NULL, NULL, 'Educación Inicial'),          -- id_docente = 6
(NULL, 'Sharon Lia Rollano Mamani',         NULL, NULL, 'Nivel Primario'),             -- id_docente = 7
(NULL, 'Silvia Eugenia Quispe Cespedes',    NULL, NULL, 'Biología y Química'),         -- id_docente = 8
(NULL, 'Soledad Albornoz',                  NULL, NULL, 'Educación Inicial'),          -- id_docente = 9
(NULL, 'Vanessa Mendoza Guzmán',            NULL, NULL, 'Idioma Extranjero (Inglés)'), -- id_docente = 10
(NULL, 'Carmen Celfa Campos Aranibar',      NULL, NULL, 'Nivel Primario'),             -- id_docente = 11
(NULL, 'Daniela Palenque Calbimonte',       NULL, NULL, 'Artes Plásticas y Música');   -- id_docente = 12

INSERT INTO materia (nombre, sigla) VALUES
('Álgebra y Matemática', 'MAT-101'),          -- id_materia = 1
('Robótica Educativa', 'ROB-501'),            -- id_materia = 2
('Comunicación y Lenguajes', 'LEN-101'),      -- id_materia = 3
('Ciencias Sociales', 'SOC-101'),             -- id_materia = 4
('Ciencias Naturales', 'CNA-101'),            -- id_materia = 5
('Desarrollo Biopsicomotriz (Inicial)', 'INI-001'); -- id_materia = 6

-- Asignación de materias a paralelos reales (id_asignacion 1..7)
INSERT INTO asignacion_materia (id_paralelo, id_materia, id_docente, horas_semanales) VALUES
(9,  1, 1,  6), -- 1ro Secundaria: Álgebra y Matemática - Prof. Rocio Calvimontes
(9,  3, 3,  6), -- 1ro Secundaria: Comunicación y Lenguajes - Prof. Sabrina Torres
(9,  4, 5,  4), -- 1ro Secundaria: Ciencias Sociales - Prof. Sebastian Caballero
(13, 2, 2,  4), -- 5to Secundaria: Robótica Educativa - Prof. Ruben Arteaga
(12, 1, 1,  6), -- 4to Secundaria: Álgebra y Matemática - Prof. Rocio Calvimontes
(3,  1, 7,  6), -- 1ro Primaria: Matemática - Prof. Sharon Rollano
(1,  6, 6, 15); -- 1ra Sección Inicial: Desarrollo Biopsicomotriz - Prof. Senit Salinas

-- ============================================================================
-- 9. CALIFICACIONES (Dimensiones Ser, Saber, Hacer, Decidir y Literal Inicial)
-- ============================================================================
INSERT INTO calificacion (id_inscripcion, id_asignacion, id_periodo, nota_ser, nota_saber, nota_hacer, nota_decidir, nota_autoevaluacion, nota_trimestral, valoracion_literal, tuvo_recuperacion) VALUES
-- Secundaria (Escala 0-100 desglosada por dimensiones)
(15, 1, 1, 5.00, 38.00, 35.00, 5.00, 5.00, 88.00, NULL, FALSE), -- Yusuf Aliaga (1ro Sec - Álgebra 1er Trim)
(15, 1, 2, 5.00, 40.00, 37.00, 5.00, 5.00, 92.00, NULL, FALSE), -- Yusuf Aliaga (1ro Sec - Álgebra 2do Trim)
(16, 1, 1, 4.00, 22.00, 20.00, 4.00, 4.00, 54.00, NULL, TRUE),  -- Samir Alvarado (Aprobó con recuperación)
(16, 3, 1, 4.00, 16.00, 18.00, 3.00, 4.00, 45.00, NULL, FALSE), -- Samir Alvarado (Reprobado en Sociales < 51)
(20, 4, 1, 5.00, 42.00, 38.00, 5.00, 5.00, 95.00, NULL, FALSE), -- Geiser Balderrama (5to Sec - Robótica)
(26, 5, 1, 5.00, 39.00, 36.00, 5.00, 5.00, 90.00, NULL, FALSE), -- Laila Astete (4to Sec - Álgebra)
-- Primaria
(7,  6, 1, 5.00, 35.00, 34.00, 5.00, 5.00, 84.00, NULL, FALSE), -- Pedro Amachuy (1ro Prim - Matemática)
-- Inicial (Evaluación cualitativa / literal según regla RN09)
(1,  7, 1, NULL, NULL,  NULL,  NULL, NULL, NULL,  'Desarrollo Óptimo', FALSE), -- Logan Araujo (1ra Sección)
(2,  7, 1, NULL, NULL,  NULL,  NULL, NULL, NULL,  'Desarrollo Pleno',  FALSE); -- Caleb Sotar (1ra Sección)

-- ============================================================================
-- 10. ASISTENCIAS POR MATERIA / CLASE (Con casos de Atraso y Licencia)
-- ============================================================================
INSERT INTO asistencia (id_inscripcion, id_asignacion, fecha, estado, observacion) VALUES
-- 1ro Secundaria - Álgebra (id_asignacion = 1)
(15, 1, '2026-03-02', 'Presente', NULL),
(15, 1, '2026-03-04', 'Presente', NULL),
(15, 1, '2026-03-06', 'Atraso',   'Llegó 10 minutos tarde'),
(16, 1, '2026-03-02', 'Atraso',   'Atraso 1'),
(16, 1, '2026-03-04', 'Atraso',   'Atraso 2'),
(16, 1, '2026-03-06', 'Atraso',   'Atraso 3 (acumula 1 falta equivalente)'),
(16, 1, '2026-03-09', 'Falta',    'Inasistencia sin justificar'),
(17, 1, '2026-03-02', 'Licencia', 'Permiso médico presentado por tutor'),
-- 5to Secundaria - Robótica (id_asignacion = 4)
(20, 4, '2026-03-03', 'Presente', NULL),
(18, 4, '2026-03-03', 'Presente', NULL),
-- 4to Secundaria - Álgebra (id_asignacion = 5)
(26, 5, '2026-03-05', 'Presente', NULL);

COMMIT;