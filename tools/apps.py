import difflib
import json
import os
import re
import subprocess
import time
import unicodedata
from pathlib import Path

from memory.store import carpeta_datos
from tools.registro import herramienta

_cache = None
_VIGENCIA = 24 * 3600  # re-escanea las apps una vez al día
_ARCHIVO = "apps2.json"
_NO_JUEGOS = ("redistributable", "steamworks", "proton", "steam linux runtime")


def _norm(texto):
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", " ", texto).strip()


def _apps_inicio():
    """Lista las apps del menú Inicio (incluye las de Microsoft Store)."""
    comando = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
               "Get-StartApps | ConvertTo-Json -Compress")
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command", comando],
        capture_output=True, text=True, encoding="utf-8", timeout=60,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    datos = json.loads(r.stdout or "[]")
    if isinstance(datos, dict):
        datos = [datos]
    return [{"nombre": d["Name"], "id": d["AppID"]}
            for d in datos if d.get("Name") and d.get("AppID")]


def _carpetas_steam():
    """Dónde está instalado Steam (lo lee del registro de Windows)."""
    bases = []
    try:
        import winreg
        for raiz, clave, valor in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(raiz, clave) as k:
                    bases.append(Path(winreg.QueryValueEx(k, valor)[0]))
            except OSError:
                pass
    except ImportError:
        pass
    return bases


def _juegos_steam(bases):
    """Lee los juegos instalados de Steam (en todas sus bibliotecas/discos)."""
    bibliotecas = []
    for base in bases:
        bibliotecas.append(base)
        vdf = base / "steamapps" / "libraryfolders.vdf"
        if vdf.exists():
            texto = vdf.read_text(encoding="utf-8", errors="ignore")
            for ruta in re.findall(r'"path"\s+"([^"]+)"', texto):
                bibliotecas.append(Path(ruta.replace("\\\\", "\\")))
    juegos, vistos = [], set()
    for lib in bibliotecas:
        for acf in (lib / "steamapps").glob("appmanifest_*.acf"):
            try:
                texto = acf.read_text(encoding="utf-8", errors="ignore")
                appid = re.search(r'"appid"\s+"(\d+)"', texto).group(1)
                nombre = re.search(r'"name"\s+"([^"]+)"', texto).group(1)
            except (AttributeError, OSError):
                continue
            if appid in vistos or any(x in nombre.lower() for x in _NO_JUEGOS):
                continue
            vistos.add(appid)
            juegos.append({"nombre": nombre, "id": f"steam://rungameid/{appid}"})
    return juegos


def _escanear():
    try:
        steam = _juegos_steam(_carpetas_steam())
    except Exception as e:
        print(f"[apps] No pude leer los juegos de Steam: {e}")
        steam = []
    return steam + _apps_inicio()  # los de Steam primero: abren más fiable


def cargar_apps(forzar=False):
    global _cache
    if _cache is not None and not forzar:
        return _cache
    ruta = carpeta_datos() / _ARCHIVO
    if not forzar and ruta.exists() and time.time() - ruta.stat().st_mtime < _VIGENCIA:
        _cache = json.loads(ruta.read_text(encoding="utf-8"))
        return _cache
    _cache = _escanear()
    ruta.write_text(json.dumps(_cache, ensure_ascii=False), encoding="utf-8")
    return _cache


def buscar_app(consulta, apps):
    """Busca por nombre: exacto, que empiece igual, que lo contenga o parecido."""
    q = _norm(consulta)
    if not q:
        return None
    nombres = {}
    for a in apps:
        nombres.setdefault(_norm(a["nombre"]), a)
    if q in nombres:
        return nombres[q]
    empieza = [n for n in nombres if n.startswith(q)]
    if empieza:
        return nombres[min(empieza, key=len)]
    contiene = [n for n in nombres if q in n]
    if contiene:
        return nombres[min(contiene, key=len)]
    dentro = [n for n in nombres if len(n) >= 3 and n in q]  # "el spotify" -> spotify
    if dentro:
        return nombres[max(dentro, key=len)]
    cerca = difflib.get_close_matches(q, list(nombres), n=1, cutoff=0.6)
    return nombres[cerca[0]] if cerca else None


@herramienta
def abrir_app(nombre: str) -> str:
    """Abre una aplicación o juego instalado en el PC (Spotify, Discord, Chrome, juegos de Steam, etc.).

    Args:
        nombre: Nombre de la aplicación o juego, por ejemplo "Spotify".
    """
    app = buscar_app(nombre, cargar_apps())
    if app is None:  # quizá la instalaron hace poco: re-escanea una vez
        app = buscar_app(nombre, cargar_apps(forzar=True))
    if app is None:
        return f"No encontré ninguna aplicación llamada {nombre}."
    if app["id"].startswith("steam://"):
        os.startfile(app["id"])
    else:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app['id']}"])
    return f"Abriendo {app['nombre']}."