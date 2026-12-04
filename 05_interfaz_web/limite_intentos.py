"""
limite_intentos.py - Frena a quien intenta adivinar contraseñas probando muchas.

Reglas (dentro de una ventana de 5 minutos):
  - 5 fallos seguidos con la MISMA cuenta desde el MISMO equipo (IP)
        → esa cuenta queda bloqueada 5 minutos SOLO para ese equipo.
  - 20 fallos desde un mismo equipo, probando cualquier cuenta
        → ese equipo queda bloqueado 5 minutos.

¿Por qué no bloquear la cuenta para todos? Porque así cualquiera podría dejar
sin acceso a un docente equivocándose 5 veces a propósito con su username.

Los contadores viven en la memoria del servidor (un diccionario): si el
servidor se reinicia, se borran. Es suficiente para un sitio con un solo servidor.
"""

import threading
import time

MAX_POR_CUENTA = 5
MAX_POR_EQUIPO = 20
VENTANA = 5 * 60        # segundos en que se cuentan los fallos
ESPERA = 5 * 60         # segundos de bloqueo

_registro = {}          # clave → {"fallos": n, "desde": t, "hasta": t_bloqueo}
_candado = threading.Lock()   # el servidor atiende varias visitas a la vez


def _claves(ip, username):
    return [(("cuenta", ip, username.lower()), MAX_POR_CUENTA), (("equipo", ip), MAX_POR_EQUIPO)]


def segundos_de_espera(ip, username, ahora=None):
    """0 si puede intentar; si no, cuántos segundos le faltan."""
    ahora = time.monotonic() if ahora is None else ahora
    with _candado:
        restantes = [_registro[c]["hasta"] - ahora for c, _ in _claves(ip, username) if c in _registro]
    return max([0] + [int(r) + 1 for r in restantes if r > 0])


def registrar_fallo(ip, username, ahora=None):
    ahora = time.monotonic() if ahora is None else ahora
    with _candado:
        if len(_registro) > 10_000:   # limpieza: que la memoria no crezca sin fin
            for c in [c for c, d in _registro.items() if d["desde"] + VENTANA < ahora and d["hasta"] < ahora]:
                del _registro[c]
        for clave, maximo in _claves(ip, username):
            d = _registro.get(clave)
            if d is None or d["desde"] + VENTANA < ahora:      # ventana nueva
                d = _registro[clave] = {"fallos": 0, "desde": ahora, "hasta": 0}
            d["fallos"] += 1
            if d["fallos"] >= maximo:
                d.update(fallos=0, desde=ahora, hasta=ahora + ESPERA)


def registrar_exito(ip, username):
    """Al entrar bien, se olvidan los fallos de ESA cuenta en ese equipo."""
    with _candado:
        _registro.pop(("cuenta", ip, username.lower()), None)
