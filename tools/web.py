import os
import subprocess
import webbrowser
from urllib.parse import quote_plus

from tools import contexto
from tools.registro import herramienta

# nombre que dice la persona -> nombre del .exe registrado en Windows
_NAVEGADORES = {"brave": "brave", "chrome": "chrome", "google chrome": "chrome",
                "edge": "msedge", "microsoft edge": "msedge", "firefox": "firefox",
                "opera": "opera"}


def _ruta_navegador(exe):
    """Busca dónde está instalado un navegador (en el registro de Windows)."""
    try:
        import winreg
    except ImportError:
        return None
    for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            clave = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}.exe"
            with winreg.OpenKey(raiz, clave) as k:
                return str(winreg.QueryValueEx(k, None)[0]).strip('"')
        except OSError:
            continue
    return None


def abrir_url(url, navegador=""):
    """Abre la URL en el navegador pedido. Devuelve False si no lo encontró y usó el
    predeterminado."""
    exe = _NAVEGADORES.get(str(navegador).lower().strip())
    if exe:
        ruta = _ruta_navegador(exe)
        if ruta:
            subprocess.Popen([ruta, url])
            return True
    webbrowser.open(url)
    return not exe


def _donde(navegador):
    return f", en {navegador.strip().capitalize()}" if navegador else ""


def _aviso(navegador, ok):
    return "" if ok else f" No encontré {navegador}; lo abrí en tu navegador predeterminado."


@herramienta
def abrir_pagina(direccion: str, navegador: str = "") -> str:
    """Abre una página web, en el navegador que el usuario pida o en el predeterminado.

    Args:
        direccion: Dirección o dominio de la página, por ejemplo "youtube.com".
        navegador: Opcional: "brave", "chrome", "edge" o "firefox". Vacío = el predeterminado.
    """
    if not direccion.startswith(("http://", "https://")):
        direccion = "https://" + direccion
    ok = abrir_url(direccion, navegador)
    return f"Abriendo {direccion}{_donde(navegador)}." + _aviso(navegador, ok)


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
    """Muestra los resultados de una búsqueda en YouTube (no reproduce nada).

    Args:
        consulta: Lo que se quiere buscar.
    """
    webbrowser.open("https://www.youtube.com/results?search_query=" + quote_plus(consulta))
    return f"Buscando {consulta} en YouTube."


@herramienta
def reproducir_en_youtube(consulta: str, navegador: str = "") -> str:
    """Reproduce una canción o video: busca en YouTube y abre el primer resultado.
    Es la forma de poner una canción concreta a sonar.

    Args:
        consulta: Nombre de la canción o video, con el artista si se conoce.
        navegador: Opcional: "brave", "chrome", "edge" o "firefox". Vacío = el predeterminado.
    """
    contexto.ultima_cancion = consulta
    try:
        from yt_dlp import YoutubeDL
        opciones = {"quiet": True, "no_warnings": True, "extract_flat": True,
                    "skip_download": True}
        with YoutubeDL(opciones) as ydl:
            info = ydl.extract_info(f"ytsearch1:{consulta}", download=False)
        entradas = info.get("entries") or []
        if not entradas:
            return f"No encontré {consulta} en YouTube."
        entrada = entradas[0]
        url = entrada.get("url") or f"https://www.youtube.com/watch?v={entrada['id']}"
        print(f"[youtube] {entrada.get('title', '?')} -> {url}")
    except Exception as e:  # sin yt-dlp o sin internet: al menos mostramos la búsqueda
        print(f"[youtube] No pude resolver el video: {e}")
        ok = abrir_url("https://www.youtube.com/results?search_query=" + quote_plus(consulta),
                       navegador)
        return (f"No pude reproducirla directo, te abrí la búsqueda de {consulta} en YouTube."
                + _aviso(navegador, ok))
    ok = abrir_url(url, navegador)
    return f"Reproduciendo {consulta} en YouTube{_donde(navegador)}." + _aviso(navegador, ok)


@herramienta
def buscar_en_spotify(consulta: str) -> str:
    """Abre la búsqueda de una canción, artista o álbum en la app de Spotify.
    Solo muestra los resultados: no puede ponerla a sonar.

    Args:
        consulta: Lo que se quiere buscar.
    """
    try:
        os.startfile("spotify:search:" + quote_plus(consulta))
    except Exception:
        return "No pude abrir Spotify. Puede que no esté instalado."
    return f"Te abrí la búsqueda de {consulta} en Spotify. No puedo darle play desde aquí."