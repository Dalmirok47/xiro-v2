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
SILENCIO_FIN = 0.9    # segundos de silencio para dar la frase por terminada
MAX_FRASE = 15        # segundos máximos por frase
MIN_FRASE = 0.4       # ignora ruidos más cortos que esto
MODELO = "large-v3-turbo"   # más preciso que "small". Si te falta VRAM: "medium" o "small"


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


def _probar(modelo):
    """Los errores de DLL salen al transcribir, no al cargar: hacemos una prueba rápida."""
    segmentos, _ = modelo.transcribe(np.zeros(SR, dtype="float32"), language="es")
    list(segmentos)


class Oyente:
    def __init__(self, modelo=MODELO):
        # La primera vez descarga el modelo (turbo ~1.6 GB, small ~460 MB).
        self.modelo = self._cargar(modelo)
        self.umbral = 0.015

    def _cargar(self, modelo):
        """GPU con el modelo pedido; si falla, GPU con 'small'; si no, CPU."""
        _agregar_dlls_cuda()
        try:
            m = WhisperModel(modelo, device="cuda", compute_type="int8_float16")
            _probar(m)
            print(f"[xiro] Whisper ({modelo}) corriendo en la GPU")
            return m
        except Exception as e:
            print(f"[xiro] No pude cargar {modelo} en la GPU ({e}). Pruebo con 'small'.")
        try:
            m = WhisperModel("small", device="cuda", compute_type="float16")
            _probar(m)
            print("[xiro] Whisper (small) corriendo en la GPU")
            return m
        except Exception as e:
            print(f"[xiro] No pude usar la GPU ({e}). Uso CPU.")
        return WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=8)

    def calibrar(self, segundos=1.5):
        """Mide el ruido de fondo para decidir qué cuenta como voz."""
        audio = sd.rec(int(segundos * SR), samplerate=SR, channels=1, dtype="float32")
        sd.wait()
        muestras = audio[:, 0]
        bloques = muestras[: len(muestras) // BLOQUE * BLOQUE].reshape(-1, BLOQUE)
        rms = np.sqrt(np.mean(bloques ** 2, axis=1))
        ruido = float(np.percentile(rms, 90))
        self.umbral = min(0.05, max(0.012, ruido * 2.5))
        print(f"[mic] ruido de fondo {ruido:.4f} -> umbral de voz {self.umbral:.4f}")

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
            audio, language="es", beam_size=5, vad_filter=True,
            condition_on_previous_text=False, hotwords="Xiro",
            initial_prompt="Conversación en español con el asistente Xiro.",
        )
        partes = []
        for s in segmentos:
            texto = s.text.strip()
            # descarta lo que Whisper "inventa" con ruido o música de fondo
            if (s.no_speech_prob > 0.6 and s.avg_logprob < -1.0) or s.avg_logprob < -1.6:
                print(f"[ruido] descarté: {texto}")
                continue
            partes.append(texto)
        return " ".join(partes).strip()