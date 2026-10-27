import asyncio
import os
import random
import tempfile
import time

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import edge_tts
import pygame

from core.bus import bus
from core.estados import Estado

# Otras voces: es-CO-GonzaloNeural (hombre), es-MX-DaliaNeural, es-ES-ElviraNeural
VOZ = "es-CO-SalomeNeural"


class Hablante:
    def __init__(self, voz=VOZ):
        pygame.mixer.init()
        self.voz = voz
        self.ruta = os.path.join(tempfile.gettempdir(), f"xiro_voz_{os.getpid()}.mp3")

    def decir(self, texto):
        if not texto:
            return
        try:
            asyncio.run(edge_tts.Communicate(texto, self.voz).save(self.ruta))
        except Exception as e:  # sin internet, etc.
            print(f"[voz] No pude generar el audio: {e}")
            return
        bus.emitir("estado", Estado.HABLANDO)
        pygame.mixer.music.load(self.ruta)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            bus.emitir("nivel", random.uniform(0.25, 0.8))  # pulso del orbe
            time.sleep(0.06)
        pygame.mixer.music.unload()
        bus.emitir("nivel", 0.0)