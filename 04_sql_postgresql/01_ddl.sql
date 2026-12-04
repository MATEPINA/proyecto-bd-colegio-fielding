-- ============================================================================
-- PROYECTO: Base de Datos - Colegio Fielding Bolivia
-- ARCHIVO:  01_ddl.sql (Creación de las 19 tablas en PostgreSQL - 3FN)
-- ============================================================================



-- ============================================================================
-- BLOQUE G1: ESTRUCTURA ACADÉMICA Y TARIFAS
-- ============================================================================

CREATE TABLE usuario (
    id_usuario INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre_completo VARCHAR(120) NOT NULL,
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    rol VARCHAR(20) NOT NULL CHECK (rol IN ('Secretaria_Caja', 'Direccion', 'Docente')),
    activo BOOLEAN NOT NULL DEFAULT TRUE   -- Paso 11 (ver 07_usuario_activo.sql)
);

CREATE TABLE gestion (
    id_gestion INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    anio INTEGER NOT NULL UNIQUE CHECK (anio >= 2024),
    dia_vencimiento INTEGER NOT NULL DEFAULT 10 CHECK (dia_vencimiento BETWEEN 1 AND 28),
    estado VARCHAR(15) NOT NULL DEFAULT 'Activa' CHECK (estado IN ('Activa', 'Cerrada'))
);

CREATE TABLE nivel (
    id_nivel INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre VARCHAR(30) NOT NULL UNIQUE CHECK (nombre IN ('Inicial', 'Primaria', 'Secundaria'))
);

CREATE TABLE grado (
    id_grado INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_nivel INTEGER NOT NULL REFERENCES nivel(id_nivel),
    nombre VARCHAR(40) NOT NULL,
    numero_orden INTEGER NOT NULL CHECK (numero_orden BETWEEN 1 AND 6),
    UNIQUE (id_nivel, nombre)
);

CREATE TABLE paralelo (
    id_paralelo INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_grado INTEGER NOT NULL REFERENCES grado(id_grado),
    id_gestion INTEGER NOT NULL REFERENCES gestion(id_gestion),
    letra VARCHAR(5) NOT NULL DEFAULT 'U',
    cupo_maximo INTEGER NOT NULL DEFAULT 40 CHECK (cupo_maximo > 0),
    UNIQUE (id_grado, id_gestion, letra)
);

CREATE TABLE tarifa_nivel (
    id_tarifa INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_nivel INTEGER NOT NULL REFERENCES nivel(id_nivel),
    id_gestion INTEGER NOT NULL REFERENCES gestion(id_gestion),
    costo_matricula NUMERIC(10,2) NOT NULL CHECK (costo_matricula >= 0),
    costo_mensualidad NUMERIC(10,2) NOT NULL CHECK (costo_mensualidad > 0),
    UNIQUE (id_nivel, id_gestion)
);

-- ============================================================================
-- BLOQUE G2: PERSONAS E INSCRIPCIÓN
-- ============================================================================

CREATE TABLE tutor (
    id_tutor INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre_completo VARCHAR(120) NOT NULL,
    parentesco VARCHAR(30) DEFAULT 'Tutor',
    ci VARCHAR(25) UNIQUE,
    telefono VARCHAR(50)
);

CREATE TABLE estudiante (
    id_estudiante INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_tutor INTEGER NOT NULL REFERENCES tutor(id_tutor),
    nombre_completo VARCHAR(120) NOT NULL,
    genero CHAR(1) CHECK (genero IN ('M', 'F')),
    fecha_nacimiento DATE,
    lugar_nacimiento VARCHAR(60),
    direccion_actual VARCHAR(200),
    ci VARCHAR(25) UNIQUE,
    rude VARCHAR(30) UNIQUE
);

CREATE TABLE inscripcion (
    id_inscripcion INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_estudiante INTEGER NOT NULL REFERENCES estudiante(id_estudiante),
    id_paralelo INTEGER NOT NULL REFERENCES paralelo(id_paralelo),
    id_gestion INTEGER NOT NULL REFERENCES gestion(id_gestion),
    fecha_inscripcion DATE NOT NULL DEFAULT CURRENT_DATE,
    mes_inicio INTEGER NOT NULL DEFAULT 2 CHECK (mes_inicio BETWEEN 2 AND 11),
    orden_hermano INTEGER NOT NULL DEFAULT 1 CHECK (orden_hermano >= 1),
    porcentaje_descuento NUMERIC(5,2) NOT NULL DEFAULT 0 CHECK (porcentaje_descuento BETWEEN 0 AND 100),
    estado VARCHAR(20) NOT NULL DEFAULT 'Activo' CHECK (estado IN ('Activo', 'Retirado', 'Concluido', 'Oyente')),
    fecha_retiro DATE,
    UNIQUE (id_estudiante, id_gestion),
    CHECK (fecha_retiro IS NULL OR fecha_retiro >= fecha_inscripcion)
);

-- ============================================================================
-- BLOQUE G3: COBROS Y CAJA
-- ============================================================================

CREATE TABLE concepto_cobro (
    id_concepto INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre VARCHAR(60) NOT NULL UNIQUE,
    tipo_concepto VARCHAR(20) NOT NULL CHECK (tipo_concepto IN ('Matricula', 'Mensualidad', 'Extra')),
    monto_referencial NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (monto_referencial >= 0)
);

CREATE TABLE cargo_estudiante (
    id_cargo INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_inscripcion INTEGER NOT NULL REFERENCES inscripcion(id_inscripcion),
    id_concepto INTEGER NOT NULL REFERENCES concepto_cobro(id_concepto),
    mes_numero INTEGER CHECK (mes_numero IS NULL OR mes_numero BETWEEN 2 AND 11),
    fecha_vencimiento DATE NOT NULL,
    monto_base NUMERIC(10,2) NOT NULL CHECK (monto_base >= 0),
    descuento_hermano NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (descuento_hermano >= 0),
    descuento_anticipado NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (descuento_anticipado >= 0),
    monto_final NUMERIC(10,2) NOT NULL CHECK (monto_final >= 0),
    saldo_pendiente NUMERIC(10,2) NOT NULL CHECK (saldo_pendiente >= 0),
    estado VARCHAR(20) NOT NULL DEFAULT 'Pendiente'
        CHECK (estado IN ('Pendiente', 'Parcial', 'Pagado', 'Atrasado', 'No_Exigible')),
    CHECK (saldo_pendiente <= monto_final)
);

CREATE TABLE recibo (
    id_recibo INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    numero_recibo VARCHAR(25) NOT NULL UNIQUE,
    id_tutor INTEGER NOT NULL REFERENCES tutor(id_tutor),
    id_usuario INTEGER NOT NULL REFERENCES usuario(id_usuario),
    fecha_emision TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    metodo_pago VARCHAR(20) NOT NULL CHECK (metodo_pago IN ('Efectivo', 'QR', 'Transferencia')),
    total_recibo NUMERIC(10,2) NOT NULL CHECK (total_recibo > 0),
    observacion VARCHAR(200)
);

CREATE TABLE detalle_recibo (
    id_detalle INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_recibo INTEGER NOT NULL REFERENCES recibo(id_recibo),
    id_cargo INTEGER NOT NULL REFERENCES cargo_estudiante(id_cargo),
    monto_abonado NUMERIC(10,2) NOT NULL CHECK (monto_abonado > 0)
);

-- ============================================================================
-- BLOQUE G4: NOTAS Y ASISTENCIAS
-- ============================================================================

CREATE TABLE periodo (
    id_periodo INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_gestion INTEGER NOT NULL REFERENCES gestion(id_gestion),
    nombre VARCHAR(40) NOT NULL,
    numero_periodo INTEGER NOT NULL CHECK (numero_periodo BETWEEN 1 AND 3),
    fecha_inicio DATE NOT NULL,
    fecha_fin DATE NOT NULL,
    estado VARCHAR(15) NOT NULL DEFAULT 'Abierto' CHECK (estado IN ('Abierto', 'Cerrado')),
    UNIQUE (id_gestion, numero_periodo),
    CHECK (fecha_fin >= fecha_inicio)
);

CREATE TABLE docente (
    id_docente INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_usuario INTEGER UNIQUE REFERENCES usuario(id_usuario),
    nombre_completo VARCHAR(120) NOT NULL,
    ci VARCHAR(25) UNIQUE,
    telefono VARCHAR(30),
    especialidad VARCHAR(80)
);

CREATE TABLE materia (
    id_materia INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre VARCHAR(80) NOT NULL UNIQUE,
    sigla VARCHAR(15) NOT NULL UNIQUE
);

CREATE TABLE asignacion_materia (
    id_asignacion INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_paralelo INTEGER NOT NULL REFERENCES paralelo(id_paralelo),
    id_materia INTEGER NOT NULL REFERENCES materia(id_materia),
    id_docente INTEGER NOT NULL REFERENCES docente(id_docente),
    horas_semanales INTEGER CHECK (horas_semanales IS NULL OR horas_semanales > 0),
    UNIQUE (id_paralelo, id_materia)
);

CREATE TABLE calificacion (
    id_calificacion INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_inscripcion INTEGER NOT NULL REFERENCES inscripcion(id_inscripcion),
    id_asignacion INTEGER NOT NULL REFERENCES asignacion_materia(id_asignacion),
    id_periodo INTEGER NOT NULL REFERENCES periodo(id_periodo),
    nota_ser NUMERIC(5,2) CHECK (nota_ser IS NULL OR nota_ser BETWEEN 0 AND 10),
    nota_saber NUMERIC(5,2) CHECK (nota_saber IS NULL OR nota_saber BETWEEN 0 AND 45),
    nota_hacer NUMERIC(5,2) CHECK (nota_hacer IS NULL OR nota_hacer BETWEEN 0 AND 40),
    nota_decidir NUMERIC(5,2) CHECK (nota_decidir IS NULL OR nota_decidir BETWEEN 0 AND 10),
    nota_autoevaluacion NUMERIC(5,2) CHECK (nota_autoevaluacion IS NULL OR nota_autoevaluacion BETWEEN 0 AND 5),
    nota_trimestral NUMERIC(5,2) CHECK (nota_trimestral IS NULL OR nota_trimestral BETWEEN 0 AND 100),
    valoracion_literal VARCHAR(40),
    tuvo_recuperacion BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (id_inscripcion, id_asignacion, id_periodo),
    CHECK (nota_trimestral IS NOT NULL OR valoracion_literal IS NOT NULL)
);

CREATE TABLE asistencia (
    id_asistencia INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_inscripcion INTEGER NOT NULL REFERENCES inscripcion(id_inscripcion),
    id_asignacion INTEGER NOT NULL REFERENCES asignacion_materia(id_asignacion),
    fecha DATE NOT NULL,
    estado VARCHAR(15) NOT NULL CHECK (estado IN ('Presente', 'Falta', 'Atraso', 'Licencia')),
    observacion VARCHAR(150),
    UNIQUE (id_inscripcion, id_asignacion, fecha)
);