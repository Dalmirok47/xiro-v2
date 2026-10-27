import os
import queue
import site
import sys
import time
from collections import deque

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

from core.bus import bus

SR = 16000            # frecuencia que usa whisper
BLOQUE = 1024         # ~64 ms por bloque
SILENCIO_FIN = 0.6    # segundos de silencio para dar la frase por terminada
MAX_FRASE = 15        # segundos máximos por frase
MIN_FRASE = 0.4       # ignora ruidos más cortos que esto


def _agregar_dlls_cuda():
    """Windows: hace visibles las DLL de CUDA que instala pip."""
    if sys.platform != "win32":
        return
    for base in site.getsitepackages():
        for sub in ("cublas", "cudnn"):
            ruta = os.path.join(base, "nvidia", sub, "bin")
            if os.path.isdir(ruta):
                os.add_dll_directory(ruta)
                os.environ["PATH"] = ruta + os.pathsep + os.environ["PATH"]


class Oyente:
    def __init__(self, modelo="small"):
        # La primera vez descarga el modelo (small ~460 MB).
        self.modelo = self._cargar(modelo)
        self.umbral = 0.015

    def _cargar(self, modelo):
        """Intenta usar la GPU; si algo falla, cae a CPU sin romper nada."""
        try:
            _agregar_dlls_cuda()
            m = WhisperModel(modelo, device="cuda", compute_type="float16")
            # prueba rápida: los errores de DLL salen al transcribir, no al cargar
            segmentos, _ = m.transcribe(np.zeros(SR, dtype="float32"), language="es")
            list(segmentos)
            print("[xiro] Whisper corriendo en la GPU")
            return m
        except Exception as e:
            print(f"[xiro] No pude usar la GPU ({e}). Uso CPU.")
            return WhisperModel(modelo, device="cpu", compute_type="int8", cpu_threads=8)

    def calibrar(self, segundos=1.0):
        """Mide el ruido de fondo para decidir qué cuenta como voz."""
        audio = sd.rec(int(segundos * SR), samplerate=SR, channels=1, dtype="float32")
        sd.wait()
        ruido = float(np.sqrt(np.mean(audio ** 2)))
        self.umbral = max(0.012, ruido * 3)

    def grabar_frase(self, emitir_nivel=False, espera_max=None):
        """Espera a que hables y devuelve el audio. None si pasa espera_max sin voz."""
        cola = queue.Queue()

        def callback(datos, frames, tiempo, estado):
            cola.put(datos[:, 0].copy())

        previo = deque(maxlen=5)  # ~0.3 s antes de la voz, para no cortar la 1ra sílaba
        frase = []
        hablando = False
        ultimo_sonido = 0.0
        inicio = time.time()

        with sd.InputStream(samplerate=SR, channels=1, dtype="float32",
                            blocksize=BLOQUE, callback=callback):
            while True:
                try:
                    bloque = cola.get(timeout=0.5)
                except queue.Empty:
                    continue
                rms = float(np.sqrt(np.mean(bloque ** 2)))
                if emitir_nivel:
                    bus.emitir("nivel", min(1.0, rms * 12))
                ahora = time.time()

                if not hablando:
                    previo.append(bloque)
                    if rms > self.umbral:
                        hablando = True
                        frase = list(previo)
                        ultimo_sonido = ahora
                        inicio = ahora
                    elif espera_max and ahora - inicio > espera_max:
                        return None
                else:
                    frase.append(bloque)
                    if rms > self.umbral:
                        ultimo_sonido = ahora
                    if ahora - ultimo_sonido > SILENCIO_FIN or ahora - inicio > MAX_FRASE:
                        break

        audio = np.concatenate(frase)
        if len(audio) / SR < MIN_FRASE:
            return None
        return audio

    def transcribir(self, audio):
        if audio is None:
            return ""
        segmentos, _ = self.modelo.transcribe(
            audio, language="es", beam_size=1, vad_filter=True,
            initial_prompt="Xiro, abre Spotify, sube el volumen, toma una captura.",
        )
        return " ".join(s.text.strip() for s in segmentos).strip()