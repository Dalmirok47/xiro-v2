import re
import time

from core.util import normalizar
from tools import contexto
from tools.apps import abrir_app, buscar_app, cargar_apps
from tools.registro import herramienta
from tools.web import abrir_pagina

# páginas conocidas: "abre YouTube", y también sirven dentro de una rutina
SITIOS = {"youtube": "youtube.com", "google": "google.com", "gmail": "mail.google.com",
          "facebook": "facebook.com", "instagram": "instagram.com", "netflix": "netflix.com",
          "github": "github.com", "twitter": "x.com"}


# nombres cortos que la gente usa -> nombre real de la app
ALIAS = {"vs code": "visual studio code", "vscode": "visual studio code",
         "visual code": "visual studio code", "code": "visual studio code",
         "chrome": "google chrome", "edge": "microsoft edge"}


def _resolver(item):
    """'visual studio code' -> {'tipo': 'app', ...} | 'youtube' -> {'tipo': 'web', ...} | None"""
    n = ALIAS.get(normalizar(item), normalizar(item))
    if not n:
        return None
    apps = cargar_apps()
    exactas = [a for a in apps if normalizar(a["nombre"]) == n]
    if exactas:
        return {"tipo": "app", "nombre": exactas[0]["nombre"]}
    if n in SITIOS:
        return {"tipo": "web", "dir": SITIOS[n]}
    app = buscar_app(n, apps)
    return {"tipo": "app", "nombre": app["nombre"]} if app else None


def _nombre_paso(paso):
    return paso.get("nombre") or paso["dir"]


def _buscar_rutina(nombre):
    n = normalizar(nombre)
    rutinas = contexto.memoria.listar_rutinas(contexto.usuario_id)
    for orden in (lambda r: r == n, lambda r: r.startswith(n), lambda r: n in r):
        for rn, pasos in rutinas:
            if orden(rn):
                return rn, pasos
    return None, None


@herramienta
def crear_rutina(nombre: str, aplicaciones: str) -> str:
    """Crea o reemplaza una rutina: un nombre (por ejemplo "trabajo" o "estudio") que
    abre varias apps o páginas de una sola vez.

    Args:
        nombre: Nombre de la rutina, por ejemplo "trabajo".
        aplicaciones: Las apps o páginas que abre, separadas por comas, por ejemplo "VS Code, Brave, Spotify".
    """
    items = [x.strip() for x in re.split(r"\s*,\s*", aplicaciones) if x.strip()]
    pasos, faltan = [], []
    for item in items:
        paso = _resolver(item)
        (pasos if paso else faltan).append(paso or item)
    nombre_norm = normalizar(nombre)
    if not nombre_norm:
        return "¿Cómo quieres llamar a la rutina?"
    if not pasos:
        return "No encontré ninguna de esas aplicaciones, así que no creé la rutina."
    contexto.memoria.guardar_rutina(contexto.usuario_id, nombre_norm, pasos)
    msg = f"Listo, la rutina {nombre_norm} abre: {', '.join(_nombre_paso(p) for p in pasos)}."
    if faltan:
        msg += f" No encontré: {', '.join(faltan)}."
    return msg


@herramienta
def activar_rutina(nombre: str) -> str:
    """Activa una rutina guardada: abre todas sus apps y páginas.

    Args:
        nombre: Nombre de la rutina, por ejemplo "trabajo".
    """
    rn, pasos = _buscar_rutina(nombre)
    if not pasos:
        return f"No tengo una rutina llamada {nombre}."
    abiertos = []
    for paso in pasos:
        try:
            if paso["tipo"] == "web":
                abrir_pagina(paso["dir"])
            else:
                abrir_app(paso["nombre"])
            abiertos.append(_nombre_paso(paso))
        except Exception as e:
            print(f"[rutina] No pude abrir {_nombre_paso(paso)}: {e}")
        time.sleep(1.2)  # para que las ventanas no se pisen
    return f"Activando {rn}: abrí {', '.join(abiertos)}."


@herramienta
def listar_rutinas() -> str:
    """Dice qué rutinas tiene guardadas el usuario."""
    rutinas = contexto.memoria.listar_rutinas(contexto.usuario_id)
    if not rutinas:
        return "Aún no tienes rutinas. Di, por ejemplo: crea la rutina trabajo con VS Code, Brave y Spotify."
    return "Tus rutinas: " + "; ".join(
        f"{n} ({', '.join(_nombre_paso(p) for p in pasos)})" for n, pasos in rutinas) + "."


@herramienta
def borrar_rutina(nombre: str) -> str:
    """Borra una rutina guardada.

    Args:
        nombre: Nombre de la rutina a borrar.
    """
    rn, _ = _buscar_rutina(nombre)
    if rn and contexto.memoria.borrar_rutina(contexto.usuario_id, rn):
        return f"Listo, borré la rutina {rn}."
    return f"No tengo una rutina llamada {nombre}."
