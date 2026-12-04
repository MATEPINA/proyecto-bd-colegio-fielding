# PROMPT DE MIGRACIÓN: Sistema Web del Colegio Fielding Bolivia

> **Cómo usar este archivo:** copia TODO el texto desde "INICIO DEL PROMPT" hasta "FIN DEL PROMPT" y pégalo como primer mensaje en la nueva IA.
> El **código actual** está en la carpeta del proyecto y en el repositorio **privado** de GitHub: si la IA puede leer archivos, dale la carpeta `Proyecto Base de Datos`; si no, pégale solo los archivos que vaya a tocar.
> (`PROMPT_MIGRACION_ANEXO_CODIGO.md` es una copia VIEJA del código, de los pasos 1 a 4: no la uses.)
>
> ⚠️ Este archivo NO contiene contraseñas ni el contenido del `.env`. Nunca se las pegues a ninguna IA.
>
> Última actualización: 04/12/2026 (pasos 1 a 12).

---

## ===== INICIO DEL PROMPT =====

Hola. Vas a continuar un proyecto que construí con otra IA. Quiero que actúes como **tutor senior y desarrollador experto en Python, Flask y PostgreSQL**, y que me sigas enseñando **paso a paso**. Abajo tienes el contexto completo: el proyecto, las reglas que debes respetar, todo lo construido (con las decisiones y el porqué), los errores ya resueltos y lo que falta.

**Tu primera respuesta debe ser SOLO:** (1) un resumen corto del estado actual, (2) confirmar que respetarás las reglas, y (3) preguntarme en qué quiero seguir (ver sección 10), **sin escribir código todavía**.

---

### 1. EL PROYECTO

- **Nombre:** Sistema de Gestión Académica, Inscripciones y Cobros – Colegio Fielding Bolivia.
- **Tipo:** proyecto universitario (materia de Base de Datos). **Sitio web administrativo** para el personal del colegio (no para padres ni estudiantes).
- **Roles** (`usuario.rol`, con CHECK en la BD), **estrictamente separados**:
  - `Direccion`: ve todo.
  - `Secretaria_Caja`: estudiantes, inscripciones, cobros, recibos y reportes. **No** ve docentes, materias, calificaciones, asistencia ni usuarios.
  - `Docente`: solo **sus** materias: calificaciones y asistencia. **No** ve dinero ni reportes.
- **Repositorio GitHub (PRIVADO):** `proyecto-bd-colegio-fielding` (contiene también evidencias reales del colegio: por eso debe ser privado).

### 2. TECNOLOGÍAS

| Pieza | Detalle |
|---|---|
| Lenguaje | **Python 3.9.13**, entorno virtual en `05_interfaz_web\env\` |
| Web | **Flask 3.0.3** con Blueprints (uno por módulo) |
| Base de datos | **PostgreSQL 18**, base **`bd_colegio_fielding`**, administrada con **pgAdmin 4** |
| Conector | **psycopg 3** (`psycopg[binary]==3.2.3`), `row_factory=dict_row` |
| Secretos | **python-dotenv** + `.env` (nunca en el código) |
| Servidor de producción | **waitress 3.0.2** (`servidor.py`) |
| Plantillas | **Jinja2** (herencia de `base.html`, macros) |
| Estilos / íconos | **Tailwind CSS por CDN** + colores propios en `static/js/tailwind.config.js`; **Lucide** por CDN |
| Contraseñas | `werkzeug.security` (scrypt) |
| Sistema / editor | **Windows 11**, **Visual Studio 2026** (proyecto `05_interfaz_web.pyproj`), terminal PowerShell |

`requirements.txt`: `Flask==3.0.3`, `psycopg[binary]==3.2.3`, `python-dotenv==1.0.1`, `waitress==3.0.2`.

### 3. REGLAS OBLIGATORIAS DE TRABAJO

1. No construyas todo el sistema de una sola vez.
2. No modifiques ni elimines archivos sin explicarme antes qué cambio harás.
3. Trabaja un archivo a la vez (varios archivos pequeños por paso está bien si lo explicas).
4. Antes de darme código, explica para qué sirve y cómo se relaciona con los demás archivos.
5. Dame instrucciones específicas para **Visual Studio en Windows**.
6. No supongas que sé programar; explica con ejemplos sencillos.
7. No ejecutes ni modifiques la base de datos sin avisarme y explicarme el efecto.
8. SQL siempre **parametrizado** (`%s`), nunca valores del usuario pegados en el texto SQL.
9. No pongas contraseñas en el código.
10. Nada que borre o altere datos sin **copia de seguridad** y explicación previa.
11. **Después de cada paso, espera a que confirme que funcionó.**
12. Quiero aprender mientras construyo.

**Reglas extra ya acordadas:**
- Nunca me pidas el `.env`, contraseñas ni hashes. Los respaldos (`respaldo\*.backup`) y los CSV descargados tienen datos personales: **nunca a GitHub**.
- **Desde el sitio NUNCA se borra nada** (estudiantes, docentes, materias, asignaciones, notas, asistencia, recibos): solo crear y editar. Un estudiante se "retira" con `inscripcion.estado = 'Retirado'`; una cuenta se **desactiva** (`usuario.activo = FALSE`).
- Las **cuentas no se crean desde el sitio**: las crea Dirección con `crear_cuentas_docentes.py`. **Todos los docentes comparten la misma contraseña** (decisión del colegio, aceptando el riesgo) y **no pueden cambiarla**.
- Cuando la IA prueba cosas, **no escribe en la base**: usa funciones/conexiones falsas, compara una "foto" de la base antes y después, y valida SQL con `EXPLAIN` (no ejecuta). Las pruebas reales con escritura las hago yo, con respaldo.
- Ocultar un enlace del menú NO es seguridad: cada ruta usa `@rol_requerido(...)`. Un docente que abre una materia ajena recibe **404** (no revela que existe).

### 4. ESTRUCTURA DE CARPETAS

```
Proyecto Base de Datos\              ← raíz del repositorio git (.gitignore aquí)
├── 04_sql_postgresql\
│   ├── 01_ddl.sql … 06_operaciones_vistas.sql   ← tablas, datos, consultas, vistas
│   └── 07_usuario_activo.sql        ← Paso 11: columna usuario.activo (YA ejecutado)
├── respaldo\                         ← copias de seguridad (NO se suben)
└── 05_interfaz_web\                  ← EL SITIO
    ├── .env / .env.example           ← secretos (NO se sube) / plantilla (sí)
    ├── app.py                        ← crea la app, registra Blueprints, dashboard por rol, filtros fecha/fecha_hora, errores, cabeceras de seguridad, modo nube
    ├── servidor.py                   ← arranque de PRODUCCIÓN con waitress (nube o prueba local en :8000)
    ├── db.py                         ← ÚNICO punto de conexión; ahora_bolivia()/hoy_bolivia() (GMT-4)
    ├── auth.py                       ← login/logout, g.usuario, @login_requerido, @rol_requerido, cuenta activa
    ├── limite_intentos.py            ← frena adivinar contraseñas (5 por cuenta+IP, 20 por IP, 5 min)
    ├── seguridad.py                  ← token CSRF en todo POST
    ├── estudiantes.py                ← Paso 5 (también da GESTION_ACTIVA, MESES, _escapar_like…)
    ├── inscripciones.py              ← Paso 6
    ├── cobros.py                     ← Paso 7: caja y recibos
    ├── academico.py                  ← Paso 8: docentes, materias, asignaciones
    ├── notas.py                      ← Paso 9: calificaciones, trimestres, asistencia
    ├── reportes.py                   ← Paso 10: 3 vistas, imprimir y CSV
    ├── usuarios.py                   ← Paso 11: activar/desactivar cuentas
    ├── asignar_contrasena.py         ← consola: contraseña de UNA cuenta
    ├── crear_cuentas_docentes.py     ← consola: crea cuentas docentes (misma contraseña)
    ├── static\  (img\logo_fielding.jpg, js\tailwind.config.js)
    └── templates\  base.html, login.html, dashboard.html, errores\, estudiantes\, inscripciones\,
                    cobros\, academico\, notas\, reportes\, usuarios\
```

### 5. LA BASE DE DATOS

**19 tablas** (PK `GENERATED ALWAYS AS IDENTITY`): `usuario`(…, rol, **activo**), `gestion`, `nivel`, `grado`, `paralelo`, `tarifa_nivel`, `tutor`, `estudiante`, `inscripcion`(estado Activo/Retirado/Concluido/Oyente), `concepto_cobro`(tipo Matricula/Mensualidad/Extra), `cargo_estudiante`(monto_final, saldo_pendiente, estado Pendiente/Parcial/Pagado/Atrasado/No_Exigible), `recibo`(numero_recibo REC-AAAA-NNNN), `detalle_recibo`, `periodo`(3 trimestres, Abierto/Cerrado), `docente`(id_usuario UNIQUE nullable), `materia`, `asignacion_materia`, `calificacion`(ser 10, saber 45, hacer 40, decidir 10, autoevaluación 5; nota 0–100; valoracion_literal para Inicial), `asistencia`(Presente/Falta/Atraso/Licencia; UNIQUE inscripción+asignación+fecha).

**3 vistas** (`06_operaciones_vistas.sql`): `vw_estado_cuenta_estudiantes`, `vw_boletin_trimestral`, `vw_resumen_asistencia_materia` (RN11: 3 atrasos = 1 falta).

**Estado de los datos (04/12/2026):** gestión 2026 activa (una sola), 27 inscripciones, 12 docentes (4 con cuenta), 6 materias, 7 asignaciones. Los 3 trimestres están **Cerrados** (el 3º lo cerró una operación del SQL); Dirección puede reabrirlos en *Trimestres*. Estoy cargando los datos reales a mano.

### 6. LO QUE YA CONSTRUIMOS (todo probado)

- **Pasos 1–4 (base):** conexión segura (`db.py` + `.env`), app Flask, diseño con sidebar verde por rol, dashboard distinto por rol, login real con hash, `@rol_requerido`, páginas 403/404.
- **Paso 5 – Estudiantes:** lista con buscador/filtros/paginación, ficha (datos, tutor, inscripciones, estado de cuenta, pagos con enlace al recibo, botón "Cobrar"), crear/editar con CSRF y validaciones. Sin DELETE.
- **Paso 6 – Inscripciones:** inscribir (genera cargos de matrícula y mensualidades según tarifa, descuentos por hermano), retirar.
- **Paso 7 – Cobros (`/cobros/`, `/recibos/`):** un recibo por **tutor** que puede cubrir varios hijos; **abonos parciales**; pago en **orden estricto** por estudiante (los Extras no); extras (Agenda/Seguro/Certificado) se crean y pagan en el mismo recibo; fecha pasada permitida con observación ≥ 5 caracteres; numeración `REC-{año}-NNNN` con `pg_advisory_xact_lock(7001)`; todo en UNA transacción con `FOR UPDATE` y verificación de saldos. Recibo imprimible A5 con monto en letras. Lista de recibos con filtros, totales por método y paginación.
- **Paso 8 – Académico (solo Dirección):** docentes (búsqueda sin tildes con `translate()`), materias (sigla única), asignaciones por curso (cambiar docente/horas; aviso si ya tiene notas). Sin borrar.
- **Paso 9 – Notas (`notas.py`):** *Calificaciones*: planilla por materia y trimestre (5 dimensiones, todas o ninguna, suma ≤ 100, recuperación exige ≥ 51; Inicial usa 4 valoraciones literales; upsert `ON CONFLICT`). *Trimestres*: Dirección cierra/reabre (cerrado = solo lectura para todos). *Asistencia*: por materia y fecha; la fecha debe estar en un trimestre **abierto** y no ser futura; todos empiezan en "Presente"; resumen con faltas computadas; upsert, nunca borra.
- **Paso 10 – Reportes (Dirección y Secretaría):** estado de cuenta, boletín (uno por hoja al imprimir) y asistencia, leyendo las 3 vistas; filtros; botón Imprimir y **Descargar CSV** (separador `;`, coma decimal, BOM, protección contra fórmulas `= + - @`).
- **Paso 11 – Usuarios:** columna `usuario.activo` (`07_usuario_activo.sql`, ya ejecutado). Una cuenta desactivada no entra y sale al instante. Página *Usuarios* (Dirección): lista, filtros, Activar/Desactivar; nadie se desactiva a sí mismo; nunca queda sin Dirección activa. `crear_cuentas_docentes.py` crea las cuentas que faltan (username sugerido `nombre.apellido`, misma contraseña para todos, una transacción).
- **Preparación para publicar:** `limite_intentos.py`, `servidor.py` (waitress, sin página de depuración), `EN_LA_NUBE=1` activa `ProxyFix` y cookie solo HTTPS, `DB_SSLMODE` opcional, cabeceras `X-Frame-Options`, `nosniff`, `Referrer-Policy`.
- **Paso 12 – Cierre:** `.gitignore` en la raíz, `.env.example` actualizado, eliminado `_05_interfaz_web.py` (estaba vacío), este documento actualizado, repositorio privado en GitHub.

### 7. CÓMO SE CONECTA TODO

```
Navegador → Flask (app.py) → before_app_request (auth.py: g.usuario, ¿activa?) → @rol_requerido
          → función del Blueprint → db.py (consultar_todos / consultar_uno / obtener_conexion)
          → render_template (hereda base.html)  o  Response CSV
```
- Escrituras: `with obtener_conexion() as conexion:` = una transacción (commit al salir, rollback si hay error).
- Patrón de formularios: validar en Python → si hay errores, volver a mostrar con código 400 → si está bien, guardar y `redirect` (Post/Redirect/Get) con `flash`.
- `GESTION_ACTIVA` (en `estudiantes.py`) es **SQL fijo** (una subconsulta): va dentro del texto con f-string, NO como parámetro `%s`.

### 8. ERRORES YA RESUELTOS

- Jinja no tiene `selectattr(..., "contains")` → lista + `.append`. Para importar macros que usan `request`: `{% import ... with context %}`.
- Íconos Lucide renombrados (`chart-column`, `chart-pie`, `circle-alert`).
- Búsquedas: usar `translate(lower(x), 'áéíóúüñ', 'aeiouun')` para ignorar tildes.
- `ORDER BY TRUE` no es válido en PostgreSQL (ordenar por el alias de la columna).
- La consola de Windows (cp1252) no imprime `→`: usar `PYTHONIOENCODING=utf-8`.
- Ctrl+C en la terminal detiene el programa (no copia).

### 9. CÓMO TRABAJO EN VISUAL STUDIO

- Ejecutar para programar: **Ctrl+F5** (o F5) con `app.py` como archivo de inicio → http://127.0.0.1:5000.
- Terminal: *Ver → Terminal*, en la carpeta `05_interfaz_web`:
  - `env\Scripts\python servidor.py` → prueba como en la nube (http://127.0.0.1:8000)
  - `env\Scripts\python crear_cuentas_docentes.py` / `env\Scripts\python asignar_contrasena.py`
  - `env\Scripts\python -m pip install -r requirements.txt`
- Git: *Git → Cambios de Git* para confirmar (commit) y *Push* para subir.

### 10. LO QUE FALTA

1. **Crear las cuentas docentes** con `crear_cuentas_docentes.py` (cuando tenga los datos reales).
2. **Publicar 24/7:** base en **Neon** (PostgreSQL en la nube; copiar con Backup → Restore de pgAdmin; usar el endpoint *directo*, no el "pooled", porque `db.py` envía la zona horaria en `options`) y sitio en **Render** (desde el repositorio privado, carpeta raíz `05_interfaz_web`, inicio `python servidor.py`, variables `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE=require`, `FLASK_SECRET_KEY` nueva, `EN_LA_NUBE=1`, `PYTHON_VERSION=3.9.13`). Después de publicar, la base "oficial" es la de la nube.
3. Opcional: anular recibos (7C), actualizar Python desde 3.9.

## ===== FIN DEL PROMPT =====
