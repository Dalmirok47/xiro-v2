"""Operativo: las órdenes frecuentes se resuelven en código (instantáneas y sin errores
del modelo). Si una frase no encaja aquí, devuelve None y pasa al cerebro."""
import re

from core.util import normalizar as _norm
from tools import contexto
from tools.apps import abrir_app, buscar_app, cargar_apps
from tools.recuerdos import olvidar, recordar
from tools.rutinas import ALIAS, SITIOS, activar_rutina, borrar_rutina, crear_rutina, listar_rutinas
from tools.sistema import captura_pantalla, multimedia, volumen
from tools.web import abrir_pagina, buscar_en_spotify, reproducir_en_youtube

# ---------- navegadores y plataformas ----------
_NAV = r"(?:brave|chrome|google chrome|edge|microsoft edge|firefox|opera)"
_RE_NAV_FIN = re.compile(rf"\s+(?:(?:en|con|por)\s+(?:el\s+)?)?({_NAV})$")
_RE_NAV_FIN_PREP = re.compile(rf"\s+(?:en|con|por)\s+(?:el\s+)?({_NAV})$")
_RE_NAV_PRE = re.compile(rf"\b(?:en|con)\s+(?:el\s+)?({_NAV})\b")
_RE_PLAT_FIN = re.compile(r"\s+(?:en|por)\s+(spotify|youtube)$")
_RE_PLAT_PRE = re.compile(r"\ben\s+(spotify|youtube)\b")

_PREFIJO = r"^(?:(?:xiro|si|bueno|ok|vale|dale|entonces|pues|oye|pero|por favor)\s+)*"
_RUEGO = r"(?:(?:puedes|podrias|podria|quiero que|necesito que|me)\s+)*"
_ABRIR = re.compile(
    _PREFIJO + _RUEGO
    + r"(?:abre|abres|abras|abrir|abreme|inicia|iniciar|ejecuta|ejecutar|lanza|lanzar)\s+"
    + r"(?:me\s+)?(?:(?:la|el|los|las|una|un)\s+)?(?:(?:aplicacion|app|programa|juego)\s+)?"
    + r"(?:de\s+)?(.+)$"
)
_VERBO_MUSICA = re.compile(r"\b(?:reproduce|reproduceme|reproducir|pon|ponme|poner|play)\b\s*(.*)$")
# palabras que pueden ir ANTES del verbo sin que deje de ser una orden
_RELLENO = {"si", "bueno", "ok", "vale", "dale", "entonces", "pues", "oye", "pero", "por",
            "favor", "puedes", "podrias", "podria", "quiero", "que", "necesito", "me", "en",
            "con", "el", "y", "ahora", "xiro", "youtube", "spotify", "brave", "chrome",
            "google", "edge", "microsoft", "firefox", "opera"}
_GENERICO = {"", "musica", "la musica", "cancion", "la cancion", "el tema", "el video", "algo"}
_REFERENCIA = (r"\b(?:que te pedi|que te dije|que pedi|la misma|otra vez|de nuevo|eso)\b"
               r"|^(?:la|lo|el)\s+(?:que|cual)\b")

# ---------- rutinas ----------
_ASK = r"^(?:(?:xiro|por favor|oye)\s+)*"
_RUTINA_CREAR = re.compile(
    _ASK + r"(?:crea|crear|guarda|guardar|registra|registrar|haz|hazme|arma|armame|configura)\s+"
    r"(?:(?:la|una|mi|nueva)\s+)*(?:rutina|modo)\s+(?:de\s+|llamada\s+)?(.+?)\s+"
    r"(?:con|que abra|que abre|para abrir|que incluya)\s+(.+)$")
_RUTINA_BORRAR = re.compile(
    _ASK + r"(?:borra|borrar|elimina|eliminar|quita)\s+(?:(?:la|mi)\s+)?(?:rutina|modo)\s+(?:de\s+)?(.+)$")
_RUTINA_ACTIVAR = re.compile(
    _ASK + r"(?:activa|activar|inicia|iniciar|ejecuta|ejecutar|arranca|lanza|pon|ponme|abre)\s+"
    r"(?:(?:el|la|mi)\s+)?(?:modo|rutina)\s+(?:de\s+)?(.+)$")
_RUTINA_LISTAR = re.compile(r"\b(?:que|cuales)\s+(?:rutinas|modos)\b|\b(?:mis|las)\s+rutinas\b|^rutinas$")

# ---------- memoria (se lee del texto original para conservar tildes y mayúsculas) ----------
_QUITAR = " ,.;:!?¡¿\""
_RECORDAR = re.compile(
    r"^(?:(?:xiro|oye|por favor)[\s,]+)*(?:recuerda|recu[eé]rdame|anota|apunta|memoriza|"
    r"guarda\s+en\s+(?:tu\s+)?memoria|guarda\s+que)\s*(?:que\s+|esto\s*:?\s*)?(.+)$", re.IGNORECASE)
_OLVIDAR = re.compile(
    r"^(?:(?:xiro|oye|por favor)[\s,]+)*(?:olvida|olv[ií]date\s+de|borra\s+de\s+tu\s+memoria|"
    r"elimina\s+de\s+tu\s+memoria)\s*(?:que\s+|lo\s+de\s+|sobre\s+|esto\s*:?\s*)?(.+)$", re.IGNORECASE)


def _hay(patron, t):
    return re.search(patron, t) is not None


def _lista(texto):
    """'vs code, brave y spotify' -> ['vs code', 'brave', 'spotify']"""
    return [x.strip() for x in re.split(r"\s*,\s*|\s+y\s+", texto) if x.strip()]


# ---------- rutinas ----------
def _rutinas(texto, t):
    m = _RUTINA_CREAR.match(t)
    if m:
        # las comas se pierden al normalizar: separamos desde el texto original
        original = re.search(r"(?:con|que abra|que abre|para abrir|que incluya)\s+(.+)$", texto, re.IGNORECASE)
        items = _lista(_norm_items(original.group(1) if original else m.group(2)))
        return crear_rutina(m.group(1).strip(), ", ".join(items))
    m = _RUTINA_BORRAR.match(t)
    if m:
        return borrar_rutina(m.group(1).strip())
    if _RUTINA_LISTAR.search(t):
        return listar_rutinas()
    m = _RUTINA_ACTIVAR.match(t)
    if m:
        return activar_rutina(m.group(1).strip())
    return None


def _norm_items(texto):
    """Normaliza cada elemento de una lista pero conserva las comas."""
    return ",".join(_norm(p) for p in texto.split(","))


# ---------- abrir ----------
def _quitar_calificadores(texto, estricto=False):
    """'despacito en youtube brave' -> ('despacito', 'brave', 'youtube')
    estricto=True exige "en/con/por" antes del navegador (para no confundir "Google Chrome")."""
    texto = " " + texto.strip()
    navegador = plataforma = None
    patron_nav = _RE_NAV_FIN_PREP if estricto else _RE_NAV_FIN
    cambio = True
    while cambio:
        cambio = False
        m = patron_nav.search(texto)
        if m:
            navegador = navegador or m.group(1)
            texto, cambio = texto[:m.start()], True
            continue
        m = _RE_PLAT_FIN.search(texto)
        if m:
            plataforma = plataforma or m.group(1)
            texto, cambio = texto[:m.start()], True
    return texto.strip(), navegador, plataforma


def _abrir(nombre):
    nombre = re.sub(r"\s+(por favor|gracias|ahora|ya)$", "", nombre).strip()
    sin, navegador, _ = _quitar_calificadores(nombre, estricto=True)
    if sin:                       # "abre YouTube en Brave" -> youtube + brave
        nombre = sin
    else:                         # "abre Brave" -> la app Brave, no un calificador
        navegador = None
    nombre = ALIAS.get(nombre, nombre)   # "vs code" -> "visual studio code"
    if not nombre or len(nombre.split()) > 6:
        return None
    if navegador and nombre in SITIOS:
        return abrir_pagina(SITIOS[nombre], navegador)
    if buscar_app(nombre, cargar_apps()):
        return abrir_app(nombre)
    if nombre in SITIOS:          # no hay app: la página web
        return abrir_pagina(SITIOS[nombre], navegador or "")
    return None


# ---------- música ----------
def _musica(pre, resto):
    resto, navegador, plataforma = _quitar_calificadores(resto)
    navegador = navegador or (_RE_NAV_PRE.search(pre).group(1) if _RE_NAV_PRE.search(pre) else None)
    plataforma = plataforma or (_RE_PLAT_PRE.search(pre).group(1) if _RE_PLAT_PRE.search(pre) else None)

    es_referencia = _hay(_REFERENCIA, resto)
    if resto in _GENERICO or es_referencia:
        if es_referencia or navegador or plataforma:   # "la que te pedí", "la canción en Brave"
            if contexto.ultima_cancion:
                if plataforma == "spotify":
                    return buscar_en_spotify(contexto.ultima_cancion)
                return reproducir_en_youtube(contexto.ultima_cancion, navegador or "")
            return "No recuerdo qué canción me pediste. ¿Cuál quieres que reproduzca?"
        return multimedia("reproducir")            # "reproduce la canción" = reanudar

    cancion = re.sub(r"^(?:(?:la|el|una|un)\s+)?(?:(?:cancion|musica|tema|video)\s+)?(?:de\s+)?",
                     "", resto).strip()
    if not cancion or cancion in ("youtube", "spotify"):
        return "¿Qué canción quieres que reproduzca?"
    if plataforma == "spotify":
        return buscar_en_spotify(cancion)
    return reproducir_en_youtube(cancion, navegador or "")


def intentar_atajo(texto):
    """Devuelve lo que Xiro debe decir si resolvió la orden, o None si no es un atajo."""
    t = _norm(texto)
    if not t:
        return None

    # --- rutinas («modo trabajo») ---
    r = _rutinas(texto, t)
    if r is not None:
        return r

    # --- memoria explícita ---
    if contexto.semantica is not None:
        m = _OLVIDAR.match(texto.strip())
        if m:
            return olvidar(m.group(1).strip(_QUITAR))
        m = _RECORDAR.match(texto.strip())
        if m and m.group(1).strip(_QUITAR):
            return recordar(m.group(1).strip(_QUITAR))

    # --- abrir apps, juegos y páginas ---
    m = _ABRIR.match(t)
    if m:
        return _abrir(m.group(1))

    corto = len(t.split()) <= 8  # frases largas son conversación, no órdenes sueltas

    if corto:
        # --- volumen ---
        if _hay(r"\b(volumen|sonido|audio)\b", t):
            pasos = 10 if "mucho" in t.split() else 3 if "poco" in t.split() else 5
            if _hay(r"\b(sube|subir|aumenta|aumentar|incrementa)\b|\bmas (alto|fuerte)\b", t):
                return volumen("subir", pasos)
            if _hay(r"\b(baja|bajar|disminuye|reduce|reducir)\b|\bmas (bajo|suave)\b", t):
                return volumen("bajar", pasos)
            if _hay(r"\b(silencia|silenciar|mutea|mutear|mute|quita|quitar)\b", t):
                return volumen("silenciar")
        if _hay(r"\b(silencia|silenciar|mutea|mutear|mute)\b", t):
            return volumen("silenciar")

        # --- controles de música / video ---
        if _hay(r"\b(pausa|pausar)\b", t) or _hay(r"\b(deten|detener|para)\b.*\b(musica|cancion)\b", t):
            return multimedia("pausar")
        if (_hay(r"\b(reanuda|reanudar|continua|continuar|sigue|seguir)\b.*\b(musica|cancion|reproduccion)\b", t)
                or _hay(r"\b(quita la pausa|dale play)\b", t)):
            return multimedia("reproducir")
        if _hay(r"\b(cancion|tema|pista) anterior\b|\bpon la anterior\b|\bregresa la cancion\b", t):
            return multimedia("anterior")
        if _hay(r"\b(siguiente|proxima|proximo)\b.*\b(cancion|tema|pista)\b|\bpon la siguiente\b"
                r"|\bpasa la cancion\b|\bcambia de cancion\b|\bsalta (la )?cancion\b", t):
            return multimedia("siguiente")

    # --- poner una canción (acepta títulos largos; Spotify no deja: se usa YouTube) ---
    m = _VERBO_MUSICA.search(t)
    if m and len(t.split()) <= 18 and all(p in _RELLENO for p in t[:m.start()].split()):
        return _musica(t[:m.start()], m.group(1))

    # --- captura de pantalla ---
    if corto and (_hay(r"\b(toma|tomar|tomame|haz|hazme|hacer|saca|sacar|sacame)\b.*\b(captura|pantallazo|screenshot)\b", t)
                  or t in ("captura de pantalla", "captura", "pantallazo")):
        return captura_pantalla()

    return None
