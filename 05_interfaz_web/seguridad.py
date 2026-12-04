"""
seguridad.py - Protección CSRF para TODOS los formularios POST del sitio.

¿Qué es CSRF? (Cross-Site Request Forgery = "petición falsificada")
    Imagina que tienes el sitio del colegio abierto con tu sesión iniciada
    y, en otra pestaña, entras a una página maliciosa. Esa página podría
    tener un formulario oculto que se envía solo a
    http://localhost:5000/estudiantes/nuevo. Tu navegador mandaría tu cookie
    de sesión, y el sitio creería que fuiste tú.

¿Cómo lo evitamos?
    Cada sesión recibe un "token": un código secreto y aleatorio que se
    guarda en la sesión y que se pone escondido en cada formulario del sitio:
        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    Al recibir un POST, comparamos el token del formulario con el de la
    sesión. Una página ajena no puede leer tu token, así que no puede
    copiarlo: su formulario llega sin token (o con uno falso) y se rechaza.

Se activa en app.py con:  seguridad.iniciar(app)
"""

import hmac
import secrets
from urllib.parse import urlparse

from flask import flash, redirect, request, session, url_for

CAMPO = "csrf_token"
METODOS_QUE_ESCRIBEN = {"POST", "PUT", "PATCH", "DELETE"}


def obtener_token():
    """Devuelve el token de esta sesión (lo crea la primera vez)."""
    if CAMPO not in session:
        session[CAMPO] = secrets.token_urlsafe(32)   # 43 letras al azar
    return session[CAMPO]


def _volver_atras():
    """Regresa a la página anterior solo si es de NUESTRO sitio (nunca a otro)."""
    anterior = request.referrer
    if anterior and urlparse(anterior).netloc == request.host:
        return redirect(anterior)
    return redirect(url_for("inicio"))


def verificar_token():
    """Se ejecuta antes de cada petición. Solo revisa las que escriben (POST...)."""
    if request.method not in METODOS_QUE_ESCRIBEN:
        return None   # GET (ver páginas) no necesita token

    enviado = request.form.get(CAMPO, "")
    guardado = session.get(CAMPO, "")
    # compare_digest compara "en tiempo constante": no da pistas por la demora.
    if not guardado or not hmac.compare_digest(enviado, guardado):
        flash("El formulario expiró o no es válido. Inténtalo de nuevo.", "error")
        return _volver_atras()   # la acción NO se ejecuta
    return None


def iniciar(app):
    """Conecta la protección a la aplicación."""
    app.before_request(verificar_token)
    # Así cualquier plantilla puede escribir {{ csrf_token() }}
    app.jinja_env.globals["csrf_token"] = obtener_token
