import threading
import time
import traceback

from core.bus import bus
from core.estados import Estado

VENTANA = 8.0  # segundos que sigue escuchando tras responder (sin repetir "Xiro")
_DESPEDIDAS = ("gracias", "adios", "chao", "hasta luego", "nada mas", "eso es todo")


def es_despedida(texto):
    import unicodedata
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return any(p in t for p in _DESPEDIDAS)


class Asistente(threading.Thread):
    """Hilo principal: espera 'Xiro', escucha, piensa y responde."""

    def __init__(self, memoria):
        super().__init__(daemon=True)
        self.memoria = memoria
        self.usuario_id = None
        self.cerebro = None
        self.oyente = None
        self.conversando_hasta = 0.0

    def _estado(self, estado):
        bus.emitir("estado", estado)

    def run(self):
        # Se importa aquí para que la ventana abra rápido
        from brain.cerebro import Cerebro, precargar
        from core.onboarding import registrar_usuario
        from tools.apps import cargar_apps
        from voice.activacion import separar_activacion
        from voice.listener import Oyente
        from voice.speaker import Hablante

        self._estado(Estado.PENSANDO)  # orbe girando mientras carga todo
        t_ini = time.time()
        cosas = {}

        def cargar_oyente():
            cosas["oyente"] = Oyente()

        def cargar_hablante():
            cosas["hablante"] = Hablante()

        # Todo lo lento carga a la vez, no una cosa tras otra
        hilos = [threading.Thread(target=cargar_oyente, daemon=True),
                 threading.Thread(target=cargar_hablante, daemon=True),
                 threading.Thread(target=precargar, daemon=True),
                 threading.Thread(target=self._preparar_apps, args=(cargar_apps,), daemon=True)]
        for h in hilos:
            h.start()
        hilos[0].join()
        hilos[1].join()
        oyente, hablante = cosas["oyente"], cosas["hablante"]
        self.oyente = oyente
        oyente.calibrar()
        hilos[2].join(timeout=40)  # espera a que el cerebro esté cargado en la GPU

        usuarios = self.memoria.listar_usuarios()
        if usuarios:
            self.usuario_id = usuarios[0]["id"]
            nombre = usuarios[0]["nombre"]
            self.cerebro = Cerebro(self.memoria, self.usuario_id)
            print(f"[inicio] listo en {time.time() - t_ini:.1f}s")
            hablante.decir(f"Hola {nombre}, estoy listo.", cache=True)
        else:  # primera vez: se presenta y conoce a la persona por voz
            self.usuario_id = registrar_usuario(self.memoria, oyente, hablante)
            self.cerebro = Cerebro(self.memoria, self.usuario_id)
        self._estado(Estado.REPOSO)
        print("[xiro] Listo. Di «Xiro» seguido de tu orden.")

        while True:
            try:
                self._ciclo(oyente, hablante, separar_activacion)
            except Exception:
                # Si algo falla lo mostramos y seguimos escuchando (el hilo no muere)
                print("[error] Algo falló en el ciclo:")
                traceback.print_exc()
                self.conversando_hasta = 0.0
                self._estado(Estado.REPOSO)
                time.sleep(1)

    def _ciclo(self, oyente, hablante, separar_activacion):
        restante = self.conversando_hasta - time.time()
        en_conversacion = restante > 0

        if en_conversacion:  # modo charla: no hace falta decir "Xiro"
            self._estado(Estado.ESCUCHANDO)
            audio = oyente.grabar_frase(emitir_nivel=True, espera_max=restante)
            if audio is None:
                self.conversando_hasta = 0.0
                return
            self._estado(Estado.PENSANDO)
        else:
            self._estado(Estado.REPOSO)
            audio = oyente.grabar_frase()

        t0 = time.time()
        texto = oyente.transcribir(audio)
        if not texto:
            return
        print(f"[oído] {texto}  ({time.time() - t0:.1f}s)")

        activado, comando = separar_activacion(texto)
        if not activado and not en_conversacion:
            return
        if not activado:
            comando = texto

        if not comando:  # dijo solo "Xiro": esperamos la orden
            self._estado(Estado.ESCUCHANDO)
            audio = oyente.grabar_frase(emitir_nivel=True, espera_max=6)
            self._estado(Estado.PENSANDO)
            comando = oyente.transcribir(audio)
        else:
            self._estado(Estado.PENSANDO)

        if not comando:
            self.conversando_hasta = 0.0
            return
        print(f"[orden] {comando}")
        self.procesar(comando, hablante)
        # tras responder se queda escuchando unos segundos, salvo que se despidan
        self.conversando_hasta = 0.0 if es_despedida(comando) else time.time() + VENTANA

    @staticmethod
    def _preparar_apps(cargar_apps):
        try:
            cargar_apps()
        except Exception as e:
            print(f"[apps] No pude escanear las aplicaciones: {e}")

    def _cambiar_nombre(self, nuevo, hablante):
        """Se hace en código (no con el modelo) y se confirma, porque Whisper
        a veces entiende mal los nombres."""
        from core.onboarding import _escuchar, es_afirmativo
        hablante.decir(f"¿Quieres que te llame {nuevo}? Responde sí o no.")
        if es_afirmativo(_escuchar(self.oyente, espera=8)) is True:
            self.memoria.actualizar_usuario(self.usuario_id, "nombre", nuevo)
            hablante.decir(f"Listo, ahora te llamaré {nuevo}.")
        else:
            hablante.decir("Está bien, lo dejamos como estaba.")

    def procesar(self, comando, hablante):
        from core.onboarding import detectar_cambio_nombre
        nuevo = detectar_cambio_nombre(comando)
        if nuevo:
            self._cambiar_nombre(nuevo, hablante)
            return
        # Órdenes frecuentes (abrir apps, volumen, música, captura) se resuelven en código
        from core.atajos import intentar_atajo
        respuesta = intentar_atajo(comando)
        if respuesta is not None:
            print(f"[atajo] {respuesta}")
            self.cerebro.registrar_accion(comando, respuesta)
            hablante.decir(respuesta)
            return
        t0 = time.time()
        respuesta, uso_tools = self.cerebro.responder(comando)
        print(f"[xiro] {respuesta}  ({time.time() - t0:.1f}s)")
        # Las órdenes de acción NO se guardan en el historial de conversación: si el
        # modelo ve "abre X -> Abriendo X" sin herramienta, aprende a decirlo sin hacerlo.
        if not uso_tools:
            self.memoria.guardar_mensaje(self.usuario_id, "user", comando)
            self.memoria.guardar_mensaje(self.usuario_id, "assistant", respuesta)
        hablante.decir(respuesta)