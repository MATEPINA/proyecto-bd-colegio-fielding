"""
servidor.py - Arranca el sitio con un servidor de PRODUCCIÓN (waitress).

¿Por qué no usar app.run(debug=True)?
  El servidor de desarrollo de Flask es para tu PC: con debug=True, su página
  de errores permite ejecutar código en la computadora. NUNCA debe quedar
  expuesto a internet. waitress es un servidor real, sin esa página.

Cómo se usa:
  - En tu PC (para probar como en la nube):
        env\\Scripts\\python servidor.py      →  http://127.0.0.1:8000
  - En Render (la nube): el comando de inicio es  python servidor.py
    Render indica el puerto en la variable PORT.

Para programar en Visual Studio sigue usando F5 (app.py con debug).
"""

import os

from waitress import serve

from app import app

if __name__ == "__main__":
    puerto = int(os.getenv("PORT", "8000"))
    # En la nube (hay PORT) se escucha en todas las interfaces; en tu PC, solo en ella misma.
    host = "0.0.0.0" if os.getenv("PORT") else "127.0.0.1"
    print(f"Sitio en marcha en http://{host}:{puerto}  (Ctrl+C para detener)")
    serve(app, host=host, port=puerto, threads=8)
