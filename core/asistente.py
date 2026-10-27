import threading
import time

from core.bus import bus
from core.estados import Estado


class Asistente(threading.Thread):
    """Hilo principal de voz: espera 'Xiro', escucha la orden, responde."""

    def __init__(self, memoria, usuario_id):
        super().__init__(daemon=True)
        self.memoria = memoria
        self.usuario_id = usuario_id

    def _estado(self, estado):
        bus.emitir("estado", estado)

    def run(self):
        # Se importa aquí para que la ventana abra rápido (whisper tarda en cargar)
        from voice.activacion import separar_activacion
        from voice.listener import Oyente
        from voice.speaker import Hablante

        self._estado(Estado.PENSANDO)  # orbe girando mientras carga el modelo
        oyente = Oyente()
        hablante = Hablante()
        oyente.calibrar()

        nombre = self.memoria.obtener_usuario(self.usuario_id)["nombre"]
        hablante.decir(f"Hola {nombre}, estoy listo.")
        self._estado(Estado.REPOSO)
        print("[xiro] Listo. Di «Xiro» seguido de tu orden.")

        while True:
            audio = oyente.grabar_frase()
            t0 = time.time()
            texto = oyente.transcribir(audio)
            if not texto:
                continue
            print(f"[oído] {texto}  ({time.time() - t0:.1f}s)")
            activado, comando = separar_activacion(texto)
            if not activado:
                continue

            if not comando:  # dijo solo "Xiro": esperamos la orden
                self._estado(Estado.ESCUCHANDO)
                audio = oyente.grabar_frase(emitir_nivel=True, espera_max=6)
                self._estado(Estado.PENSANDO)
                comando = oyente.transcribir(audio)
            else:
                self._estado(Estado.PENSANDO)

            if comando:
                print(f"[orden] {comando}")
                self.procesar(comando, hablante)
            self._estado(Estado.REPOSO)

    def procesar(self, comando, hablante):
        # TEMPORAL: repite lo que escuchó. Aquí se conectará el cerebro (Ollama + tools).
        self.memoria.guardar_mensaje(self.usuario_id, "user", comando)
        respuesta = f"Escuché: {comando}"
        self.memoria.guardar_mensaje(self.usuario_id, "assistant", respuesta)
        hablante.decir(respuesta)