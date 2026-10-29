"""Órdenes frecuentes resueltas en código: instantáneas y sin errores del modelo.
Si una frase no encaja aquí, devuelve None y se la pasamos al cerebro (Ollama)."""
import re
import unicodedata

from tools import contexto
from tools.apps import abrir_app, buscar_app, cargar_apps
from tools.sistema import captura_pantalla, multimedia, volumen
from tools.web import abrir_pagina, buscar_en_spotify, reproducir_en_youtube

_NAV = r"(?:brave|chrome|google chrome|edge|microsoft edge|firefox|opera)"
_RE_NAV_FIN = re.compile(rf"\s+(?:(?:en|con|por)\s+(?:el\s+)?)?({_NAV})$")
_RE_NAV_FIN_PREP = re.compile(rf"\s+(?:en|con|por)\s+(?:el\s+)?({_NAV})$")
_RE_NAV_PRE = re.compile(rf"\b(?:en|con)\s+(?:el\s+)?({_NAV})\b")
_RE_PLAT_FIN = re.compile(r"\s+(?:en|por)\s+(spotify|youtube)$")
_RE_PLAT_PRE = re.compile(r"\ben\s+(spotify|youtube)\b")

_PREFIJO = r"^(?:(?:si|bueno|ok|vale|dale|entonces|pues|oye|pero|por favor)\s+)*"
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
_REFERENCIA = re.compile(
    r"\b(?:que te pedi|que te dije|que pedi|la misma|otra vez|de nuevo|eso)\b|^(?:la|lo|el)\s+(?:que|cual)\b")
# sitios web conocidos: "abre YouTube" (si no hay una app con ese nombre)
_SITIOS = {"youtube": "youtube.com", "google": "google.com", "gmail": "mail.google.com",
           "facebook": "facebook.com", "instagram": "instagram.com", "netflix": "netflix.com",
           "github": "github.com", "twitter": "x.com"}


def _norm(texto):
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", t)).strip()


def _hay(patron, t):
    return re.search(patron, t) is not None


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
    if not nombre or len(nombre.split()) > 6:
        return None
    if navegador and nombre in _SITIOS:          # "abre YouTube en Brave"
        return abrir_pagina(_SITIOS[nombre], navegador)
    if buscar_app(nombre, cargar_apps()):
        return abrir_app(nombre)
    if nombre in _SITIOS:                         # no hay app: la página web
        return abrir_pagina(_SITIOS[nombre], navegador or "")
    return None


def _musica(pre, resto):
    resto, navegador, plataforma = _quitar_calificadores(resto)
    navegador = navegador or (_RE_NAV_PRE.search(pre).group(1) if _RE_NAV_PRE.search(pre) else None)
    plataforma = plataforma or (_RE_PLAT_PRE.search(pre).group(1) if _RE_PLAT_PRE.search(pre) else None)

    es_referencia = _hay(_REFERENCIA.pattern, resto)
    if resto in _GENERICO or es_referencia:
        pidio_lugar = bool(navegador or plataforma)
        if es_referencia or pidio_lugar:          # "la que te pedí", "la canción en Brave"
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