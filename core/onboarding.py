import re
import unicodedata

from core.bus import bus
from core.estados import Estado

_PATRON_NOMBRE = re.compile(
    r"(?:me llamo|mi nombre es|mi nombre|soy|ll[aá]mame|dime|puedes llamarme|me dicen)\s+(.+)",
    re.IGNORECASE,
)
_PATRON_CAMBIO = re.compile(
    r"(?:me\s+llames|ll[aá]mame|mi\s+nombre\s+(?:ahora\s+|ya\s+)?es|"
    r"ahora\s+me\s+llamo|me\s+llamo|c[aá]mbiame\s+el\s+nombre\s+a|"
    r"cambia\s+mi\s+nombre\s+a)\s+(.+)",
    re.IGNORECASE,
)
_RELLENO = ("el", "la", "pues", "yo", "hola", "por", "favor", "gracias", "ahora", "mejor")
_SI = {"si", "claro", "correcto", "exacto", "asi", "afirmativo", "dale", "ok", "vale", "yes", "efectivamente"}


def _norm(texto):
    texto = unicodedata.normalize("NFD", texto.lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", " ", texto)


def _limpiar_nombre(fragmento):
    fragmento = re.split(r"[,.;:!?¡¿]", fragmento)[0]
    palabras = [p for p in fragmento.split() if p.lower() not in _RELLENO]
    if not palabras or len(palabras) > 4:
        return None
    return " ".join(p[:1].upper() + p[1:] for p in palabras[:3])


def extraer_nombre(texto):
    """'Me llamo Dalmiro.' -> 'Dalmiro'. Devuelve None si no parece un nombre."""
    texto = texto.strip()
    if not texto:
        return None
    m = _PATRON_NOMBRE.search(texto)
    return _limpiar_nombre(m.group(1) if m else texto)


def detectar_cambio_nombre(texto):
    """'Quiero que me llames Dalmiro' -> 'Dalmiro'. None si no pide cambiar su nombre."""
    m = _PATRON_CAMBIO.search(texto)
    return _limpiar_nombre(m.group(1)) if m else None


def es_afirmativo(texto):
    """True = sí, False = no, None = no se entendió."""
    palabras = _norm(texto).split()
    if "no" in palabras:
        return False
    if any(p in _SI for p in palabras):
        return True
    return None


def _escuchar(oyente, espera=12):
    bus.emitir("estado", Estado.ESCUCHANDO)
    audio = oyente.grabar_frase(emitir_nivel=True, espera_max=espera)
    bus.emitir("estado", Estado.PENSANDO)
    return oyente.transcribir(audio)


def _preguntar(hablante, oyente, pregunta, cache=False, intentos=2):
    for _ in range(intentos):
        hablante.decir(pregunta, cache=cache)
        texto = _escuchar(oyente)
        if texto:
            return texto
    return ""


def registrar_usuario(memoria, oyente, hablante):
    """Primera vez: conoce a la persona por voz y guarda su perfil. Devuelve su id."""
    hablante.decir("Hola, soy Xiro, tu asistente personal. Como es la primera vez, "
                   "déjame conocerte.", cache=True)

    nombre = None
    candidato = None
    for _ in range(3):
        texto = _preguntar(hablante, oyente, "¿Cómo te llamas?", cache=True)
        candidato = extraer_nombre(texto) or candidato
        if not extraer_nombre(texto):
            continue
        hablante.decir(f"¿Te llamas {candidato}? Responde sí o no.")
        if es_afirmativo(_escuchar(oyente, espera=8)) is True:
            nombre = candidato
            break
    if not nombre:
        nombre = candidato or "Amigo"
        hablante.decir(f"Está bien, te diré {nombre}. Luego puedes pedirme que te cambie el nombre.")

    profesion = _preguntar(hablante, oyente, f"Mucho gusto, {nombre}. ¿A qué te dedicas?")
    ayuda = _preguntar(hablante, oyente,
                       "¿Y en qué quieres que te ayude en tu día a día? Cuéntame tu forma de trabajar.")
    estilo = _preguntar(hablante, oyente, "¿Prefieres que te hable de forma formal o casual?",
                        cache=True)
    formal = any(p in _norm(estilo) for p in ("formal", "serio", "profesional", "respeto"))
    tono = "formal y profesional" if formal else "casual y cercano"

    usuario_id = memoria.crear_usuario(
        nombre, profesion, tono, f"Quiere que lo ayude con: {ayuda}" if ayuda else ""
    )
    hablante.decir(f"Listo {nombre}, ya quedaste guardado. Cuando me necesites, di Xiro "
                   "y tu orden.")
    return usuario_id