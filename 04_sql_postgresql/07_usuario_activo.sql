-- ============================================================================
-- PROYECTO: Base de Datos - Colegio Fielding Bolivia
-- ARCHIVO:  07_usuario_activo.sql (Paso 11: cuentas activas / desactivadas)
-- ============================================================================
-- QUÉ HACE:
--   Agrega a la tabla "usuario" la columna "activo" (verdadero / falso).
--   - Todas las cuentas que ya existen quedan con activo = TRUE (siguen entrando).
--   - NO borra ni cambia ningún otro dato.
--   - Una cuenta con activo = FALSE no podrá iniciar sesión (lo controla el sitio).
--
-- ANTES DE EJECUTARLO: haz una copia de seguridad de bd_colegio_fielding.
-- Se puede ejecutar dos veces sin problema (IF NOT EXISTS).
-- ============================================================================

BEGIN;
    ALTER TABLE usuario
        ADD COLUMN IF NOT EXISTS activo BOOLEAN NOT NULL DEFAULT TRUE;
COMMIT;

-- Comprobación (todas deben decir "true"):
SELECT id_usuario, username, rol, activo
FROM usuario
ORDER BY id_usuario;
