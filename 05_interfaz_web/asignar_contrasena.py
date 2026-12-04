"""
asignar_contrasena.py - Pone una contraseña REAL (con hash) a un usuario.

⚠ ESTE PROGRAMA MODIFICA LA BASE DE DATOS:
   solo cambia la columna "password_hash" del usuario que elijas.
   No toca nombres, roles ni ningún otro dato.

Cómo usarlo (desde la terminal, en la carpeta 05_interfaz_web):
    env\\Scripts\\python asignar_contrasena.py

La contraseña:
  - no se muestra en pantalla mientras la escribes,
  - no se guarda en ningún archivo,
  - en la base solo se guarda su HASH (no se puede "des-hashear").
"""

from getpass import getpass

from werkzeug.security import generate_password_hash

from db import consultar_todos, consultar_uno, obtener_conexion

LARGO_MINIMO = 8


def listar_usuarios():
    """Devuelve los usuarios del sistema (sin mostrar sus hashes)."""
    return consultar_todos(
        "SELECT username, nombre_completo, rol FROM usuario ORDER BY rol, username"
    )


def buscar_usuario(username):
    """Devuelve el usuario con ese username, o None si no existe."""
    return consultar_uno(
        "SELECT id_usuario, username, nombre_completo, rol FROM usuario WHERE username = %s",
        (username,),
    )


def guardar_hash(id_usuario, password_hash):
    """
    Guarda el hash en la base de datos.
    El "with" confirma el cambio (COMMIT) si todo sale bien,
    o lo deshace (ROLLBACK) si ocurre un error.
    """
    with obtener_conexion() as conexion:
        with conexion.cursor() as cursor:
            cursor.execute(
                "UPDATE usuario SET password_hash = %s WHERE id_usuario = %s",
                (password_hash, id_usuario),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("No se actualizó exactamente 1 usuario; se canceló el cambio.")


def pedir_contrasena():
    """Pide la contraseña dos veces, sin mostrarla. Devuelve None si no es válida."""
    clave = getpass(f"Nueva contraseña (mínimo {LARGO_MINIMO} caracteres, no se verá): ")
    if len(clave) < LARGO_MINIMO:
        print(f"  ✗ Muy corta. Debe tener al menos {LARGO_MINIMO} caracteres.")
        return None
    if clave.strip() != clave:
        print("  ✗ No debe empezar ni terminar con espacios.")
        return None
    repetida = getpass("Repite la contraseña: ")
    if clave != repetida:
        print("  ✗ Las contraseñas no coinciden.")
        return None
    return clave


def main():
    print("=" * 62)
    print(" Asignar contraseña a un usuario - Colegio Fielding Bolivia")
    print("=" * 62)

    while True:
        print("\nUsuarios del sistema:")
        for u in listar_usuarios():
            print(f"  - {u['username']:<22} {u['rol']:<16} {u['nombre_completo']}")

        username = input("\nEscribe el username (o deja vacío para salir): ").strip()
        if not username:
            print("Listo. ¡Hasta luego!")
            break

        usuario = buscar_usuario(username)
        if usuario is None:
            print("  ✗ Ese username no existe. Revisa cómo está escrito.")
            continue

        print(f"\nUsuario: {usuario['nombre_completo']} ({usuario['rol']})")
        clave = pedir_contrasena()
        if clave is None:
            continue

        confirmar = input(f"¿Guardar la nueva contraseña de '{username}'? (s/n): ").strip().lower()
        if confirmar != "s":
            print("  Cancelado. No se modificó nada.")
            continue

        guardar_hash(usuario["id_usuario"], generate_password_hash(clave))
        print(f"  ✓ Contraseña guardada para '{username}'.")


# Solo se ejecuta si corres este archivo directamente.
if __name__ == "__main__":
    main()
