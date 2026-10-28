import asyncio
import hashlib
import os
import random
import tempfile
import time

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import edge_tts
import pygame

from core.bus import bus
from core.estados import Estado
from memory.store import carpeta_datos

# Otras voces: es-CO-GonzaloNeural (hombre), es-MX-DaliaNeural, es-ES-ElviraNeural
VOZ = "es-CO-SalomeNeural"


class Hablante:
    def __init__(self, voz=VOZ):
        pygame.mixer.init()
        self.voz = voz
        self.ruta = os.path.join(tempfile.gettempdir(), f"xiro_voz_{os.getpid()}.mp3")
        self.carpeta_cache = carpeta_datos() / "voz_cache"
        self.carpeta_cache.mkdir(exist_ok=True)

    def _ruta_cache(self, texto):
        clave = hashlib.md5(f"{self.voz}|{texto}".encode("utf-8")).hexdigest()[:16]
        return str(self.carpeta_cache / f"{clave}.mp3")

    def decir(self, texto, cache=False):
        """cache=True guarda el audio: frases fijas (saludos) suenan al instante."""
        if not texto:
            return
        ruta = self._ruta_cache(texto) if cache else self.ruta
        if not (cache and os.path.exists(ruta)):
            try:
                tmp = ruta + ".tmp"
                asyncio.run(edge_tts.Communicate(texto, self.voz).save(tmp))
                os.replace(tmp, ruta)
            except Exception as e:  # sin internet, etc.
                print(f"[voz] No pude generar el audio: {e}")
                return
        bus.emitir("estado", Estado.HABLANDO)
        pygame.mixer.music.load(ruta)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            bus.emitir("nivel", random.uniform(0.25, 0.8))  # pulso del orbe
            time.sleep(0.06)
        pygame.mixer.music.unload()
        bus.emitir("nivel", 0.0)