"""
crear_cuentas_docentes.py - Crea las cuentas de los docentes que todavía no tienen.

⚠ ESTE PROGRAMA MODIFICA LA BASE DE DATOS (solo si confirmas al final con "s"):
   1. Por cada docente sin cuenta: crea un usuario con rol "Docente"
      (INSERT en usuario) y lo vincula a su ficha (docente.id_usuario).
   2. Si lo eliges: pone la MISMA contraseña a las cuentas docentes que ya existen.
   No borra nada. Todo va en UNA transacción: si algo falla, no se guarda nada.

Decisión del colegio: todos los docentes usan la MISMA contraseña (la entrega
Dirección) y no pueden cambiarla desde el sitio. Cada uno tiene su propio username.

Cómo usarlo (Visual Studio → Ver → Terminal, en la carpeta 05_interfaz_web):
    env\\Scripts\\python crear_cuentas_docentes.py

La contraseña no se ve al escribirla, no se guarda en ningún archivo y en la
base solo queda su HASH (cada cuenta con su propia "sal", aunque la clave sea igual).
"""

import re
import unicodedata

from psycopg.errors import UniqueViolation
from werkzeug.security import generate_password_hash

from asignar_contrasena import pedir_contrasena
from db import consultar_todos, consultar_uno, obtener_conexion

FORMATO_USERNAME = re.compile(r"[a-z0-9][a-z0-9._]{2,49}")


# ---------------------------------------------------------------------------
# Lecturas
# ---------------------------------------------------------------------------
def docentes_sin_cuenta():
    return consultar_todos(
        "SELECT id_docente, nombre_completo FROM docente WHERE id_usuario IS NULL ORDER BY nombre_completo"
    )


def cuentas_docentes():
    return consultar_todos(
        """SELECT u.id_usuario, u.username, u.nombre_completo
           FROM usuario u WHERE u.rol = 'Docente' ORDER BY u.username"""
    )


def username_existe(username):
    return consultar_uno("SELECT 1 AS si FROM usuario WHERE username = %s", (username,)) is not None


# ---------------------------------------------------------------------------
# Username sugerido: "Rocío Jhessica Calvimontes Campos" → "rocio.calvimontes"
# ---------------------------------------------------------------------------
def sin_tildes(texto):
    """'Rocío Núñez' → 'Rocio Nunez' (separa la letra de su tilde y quita la tilde)."""
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def sugerir_username(nombre, ocupados):
    palabras = re.findall(r"[a-z0-9]+", sin_tildes(nombre).lower())
    if not palabras:
        base = "docente"
    elif len(palabras) >= 4:          # 2 nombres + 2 apellidos → nombre.primer_apellido
        base = f"{palabras[0]}.{palabras[-2]}"
    elif len(palabras) >= 2:
        base = f"{palabras[0]}.{palabras[-1]}"
    else:
        base = palabras[0]
    base = base[:45]
    sugerido, numero = base, 2
    while sugerido in ocupados or username_existe(sugerido):
        sugerido, numero = f"{base}{numero}", numero + 1
    return sugerido


def validar_username(username, ocupados):
    """Devuelve un mensaje de error, o None si está bien."""
    if not FORMATO_USERNAME.fullmatch(username):
        return "Usa de 3 a 50 caracteres: minúsculas, números, punto o guion bajo (sin espacios ni tildes)."
    if username in ocupados or username_existe(username):
        return "Ese username ya está en uso."
    return None


# ---------------------------------------------------------------------------
# Escritura: TODO en una sola transacción
# ---------------------------------------------------------------------------
def guardar(nuevas, ids_existentes, clave):
    """
    nuevas         = [{"id_docente", "nombre_completo", "username"}, ...]
    ids_existentes = id_usuario de cuentas docentes a las que se les pone la misma clave
    """
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            for n in nuevas:
                cursor.execute(
                    """INSERT INTO usuario (nombre_completo, username, password_hash, rol)
                       VALUES (%s, %s, %s, 'Docente') RETURNING id_usuario""",
                    (n["nombre_completo"], n["username"], generate_password_hash(clave)),
                )
                id_usuario = cursor.fetchone()["id_usuario"]
                cursor.execute(
                    "UPDATE docente SET id_usuario = %s WHERE id_docente = %s AND id_usuario IS NULL",
                    (id_usuario, n["id_docente"]),
                )
                if cursor.rowcount != 1:
                    raise RuntimeError(f"{n['nombre_completo']} ya tenía cuenta; se canceló todo.")
            for id_usuario in ids_existentes:
                cursor.execute(
                    "UPDATE usuario SET password_hash = %s WHERE id_usuario = %s AND rol = 'Docente'",
                    (generate_password_hash(clave), id_usuario),
                )
                if cursor.rowcount != 1:
                    raise RuntimeError("Una de las cuentas ya no existe; se canceló todo.")


# ---------------------------------------------------------------------------
# Programa
# ---------------------------------------------------------------------------
def elegir_usernames(docentes):
    nuevas, ocupados = [], set()
    print("\nDocentes SIN cuenta. Para cada uno: Enter = aceptar la sugerencia,")
    print("escribe otro username para cambiarlo, o '-' para saltarlo.\n")
    for d in docentes:
        sugerido = sugerir_username(d["nombre_completo"], ocupados)
        while True:
            respuesta = input(f"  {d['nombre_completo']:<40} username [{sugerido}]: ").strip().lower()
            if respuesta == "-":
                print("    (saltado)")
                break
            username = respuesta or sugerido
            error = validar_username(username, ocupados)
            if error:
                print(f"    ✗ {error}")
                continue
            ocupados.add(username)
            nuevas.append({**d, "username": username})
            break
    return nuevas


def main():
    print("=" * 66)
    print(" Crear cuentas de docentes - Colegio Fielding Bolivia")
    print("=" * 66)

    docentes = docentes_sin_cuenta()
    nuevas = elegir_usernames(docentes) if docentes else []
    if not docentes:
        print("\nTodos los docentes ya tienen cuenta.")

    existentes = cuentas_docentes()
    ids_existentes = []
    if existentes:
        print("\nCuentas docentes que YA existen:")
        for u in existentes:
            print(f"  - {u['username']:<24} {u['nombre_completo']}")
        if input("¿Ponerles también la MISMA contraseña? (s/n): ").strip().lower() == "s":
            ids_existentes = [u["id_usuario"] for u in existentes]

    if not nuevas and not ids_existentes:
        print("\nNo hay nada que hacer. No se modificó la base.")
        return

    clave = None
    for _ in range(3):
        clave = pedir_contrasena()
        if clave:
            break
    if not clave:
        print("Cancelado. No se modificó la base.")
        return

    print("\nRESUMEN (todavía no se guardó nada):")
    for n in nuevas:
        print(f"  + crear  {n['username']:<24} {n['nombre_completo']}")
    if ids_existentes:
        print(f"  * misma contraseña para {len(ids_existentes)} cuenta(s) docente(s) existente(s)")
    if input("¿Guardar? (s/n): ").strip().lower() != "s":
        print("Cancelado. No se modificó la base.")
        return

    try:
        guardar(nuevas, ids_existentes, clave)
    except (UniqueViolation, RuntimeError) as error:
        print(f"  ✗ No se guardó nada: {error}")
        return
    print(f"  ✓ Listo: {len(nuevas)} cuenta(s) creada(s), {len(ids_existentes)} contraseña(s) actualizada(s).")
    print("    Entrega a cada docente SU username y la contraseña en persona.")


if __name__ == "__main__":
    main()
