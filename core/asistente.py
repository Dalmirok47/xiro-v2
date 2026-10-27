import threading
import time
import traceback

from core.bus import bus
from core.estados import Estado


class Asistente(threading.Thread):
    """Hilo principal: espera 'Xiro', escucha la orden, la piensa y responde."""

    def __init__(self, memoria, usuario_id):
        super().__init__(daemon=True)
        self.memoria = memoria
        self.usuario_id = usuario_id

    def _estado(self, estado):
        bus.emitir("estado", estado)

    def run(self):
        # Se importa aquí para que la ventana abra rápido (whisper tarda en cargar)
        from brain.cerebro import Cerebro
        from tools.apps import cargar_apps
        from voice.activacion import separar_activacion
        from voice.listener import Oyente
        from voice.speaker import Hablante

        self._estado(Estado.PENSANDO)  # orbe girando mientras carga todo
        oyente = Oyente()
        hablante = Hablante()
        oyente.calibrar()
        self.cerebro = Cerebro(self.memoria, self.usuario_id)
        self.cerebro.precargar()
        threading.Thread(target=self._preparar_apps, args=(cargar_apps,), daemon=True).start()

        nombre = self.memoria.obtener_usuario(self.usuario_id)["nombre"]
        hablante.decir(f"Hola {nombre}, estoy listo.")
        self._estado(Estado.REPOSO)
        print("[xiro] Listo. Di «Xiro» seguido de tu orden.")

        while True:
            try:
                self._ciclo(oyente, hablante, separar_activacion)
            except Exception:
                # Si algo falla, lo mostramos y seguimos escuchando (el hilo no muere)
                print("[error] Algo falló en el ciclo:")
                traceback.print_exc()
                self._estado(Estado.REPOSO)
                time.sleep(1)

    def _ciclo(self, oyente, hablante, separar_activacion):
        audio = oyente.grabar_frase()
        t0 = time.time()
        texto = oyente.transcribir(audio)
        if not texto:
            return
        print(f"[oído] {texto}  ({time.time() - t0:.1f}s)")
        activado, comando = separar_activacion(texto)
        if not activado:
            return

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

    @staticmethod
    def _preparar_apps(cargar_apps):
        try:
            cargar_apps()
        except Exception as e:
            print(f"[apps] No pude escanear las aplicaciones: {e}")

    def procesar(self, comando, hablante):
        t0 = time.time()
        respuesta, uso_tools = self.cerebro.responder(comando)
        print(f"[xiro] {respuesta}  ({time.time() - t0:.1f}s)")
        # Las órdenes de acción NO se guardan en el historial de conversación: si el
        # modelo ve "abre X -> Abriendo X" sin herramienta, aprende a decirlo sin hacerlo.
        if not uso_tools:
            self.memoria.guardar_mensaje(self.usuario_id, "user", comando)
            self.memoria.guardar_mensaje(self.usuario_id, "assistant", respuesta)
        hablante.decir(respuesta)