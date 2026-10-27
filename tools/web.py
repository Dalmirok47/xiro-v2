import os
import webbrowser
from urllib.parse import quote_plus

from tools.registro import herramienta


@herramienta
def abrir_pagina(direccion: str) -> str:
    """Abre una página web en el navegador que el usuario tenga por defecto.

    Args:
        direccion: Dirección o dominio de la página, por ejemplo "youtube.com".
    """
    if not direccion.startswith(("http://", "https://")):
        direccion = "https://" + direccion
    webbrowser.open(direccion)
    return f"Abriendo {direccion}."


@herramienta
def buscar_en_google(consulta: str) -> str:
    """Busca algo en Google, en el navegador del usuario.

    Args:
        consulta: Lo que se quiere buscar.
    """
    webbrowser.open("https://www.google.com/search?q=" + quote_plus(consulta))
    return f"Buscando {consulta} en Google."


@herramienta
def buscar_en_youtube(consulta: str) -> str:
    """Busca videos en YouTube, en el navegador del usuario.

    Args:
        consulta: Lo que se quiere buscar.
    """
    webbrowser.open("https://www.youtube.com/results?search_query=" + quote_plus(consulta))
    return f"Buscando {consulta} en YouTube."


@herramienta
def buscar_en_spotify(consulta: str) -> str:
    """Busca una canción, artista o álbum en la app de Spotify.

    Args:
        consulta: Lo que se quiere buscar.
    """
    try:
        os.startfile("spotify:search:" + quote_plus(consulta))
    except Exception:
        return "No pude abrir Spotify. Puede que no esté instalado."
    return f"Buscando {consulta} en Spotify."