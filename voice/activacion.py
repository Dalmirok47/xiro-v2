import re
import unicodedata

# Whisper no siempre escribe "Xiro" igual: aceptamos variantes parecidas
VARIANTES = ("xiro", "shiro", "siro", "jiro", "hiro", "chiro", "ciro",
             "giro", "xero", "shero", "jero", "ziro")

_PATRON = re.compile(r"\b(" + "|".join(VARIANTES) + r")\b")
_SALUDOS = re.compile(r"^(oye|hey|ey|hola|ok|okay)\b[\s,.:;!?]*", re.IGNORECASE)
_LIMPIAR = " ,.;:!?¡¿-"


def _normalizar(texto):
    # minúsculas y sin tildes, manteniendo el mismo largo que el original
    return "".join(unicodedata.normalize("NFD", c)[0].lower()[:1] for c in texto)


def separar_activacion(texto):
    """Devuelve (activado, comando). Ej: 'Xiro, abre Spotify' -> (True, 'abre Spotify')"""
    texto = texto.strip()
    m = _PATRON.search(_normalizar(texto))
    if not m:
        return False, ""
    despues = texto[m.end():].strip(_LIMPIAR)
    if despues:
        return True, despues
    antes = _SALUDOS.sub("", texto[:m.start()].strip()).strip(_LIMPIAR)
    return True, antes