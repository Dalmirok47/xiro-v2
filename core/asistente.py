import threading
import time
import traceback

import config
from core.bus import bus
from core.estados import Estado

VENTANA = 8.0  # segundos que sigue escuchando tras responder (sin repetir "Xiro")
_DESPEDIDAS = ("gracias", "adios", "chao", "hasta luego", "nada mas", "eso es todo")


def es_despedida(texto):
    from core.util import normalizar
    t = normalizar(texto)
    return any(p in t for p in _DESPEDIDAS)


class Asistente(threading.Thread):
    """Hilo principal: espera 'Xiro', escucha, piensa y responde."""

    def __init__(self, memoria):
        super().__init__(daemon=True)
        self.memoria = memoria
        self.usuario_id = None
        self.cerebro = None
        self.oyente = None
        self.motor = None
        self.trazas = None
        self.extractor = None
        self.conversando_hasta = 0.0

    def _estado(self, estado):
        bus.emitir("estado", estado)

    def run(self):
        # Se importa aquí para que la ventana abra rápido
        from agents.cerebro import Cerebro
        from core.onboarding import registrar_usuario
        from engine.ollama_engine import Motor
        from learning.trazas import Trazas
        from memory.extractor import Extractor
        from memory.semantica import Semantica
        from tools.apps import cargar_apps
        from voice.activacion import separar_activacion
        from voice.listener import Oyente
        from voice.speaker import Hablante

        self._estado(Estado.PENSANDO)  # orbe girando mientras carga todo
        t_ini = time.time()
        self.motor = Motor()
        print(f"[inicio] cerebro: {self.motor.modelo} | memoria: {self.motor.embeddings}")
        cosas = {}

        def cargar_oyente():
            cosas["oyente"] = Oyente()

        def cargar_hablante():
            cosas["hablante"] = Hablante()

        # Todo lo lento carga a la vez, no una cosa tras otra
        hilos = [threading.Thread(target=cargar_oyente, daemon=True),
                 threading.Thread(target=cargar_hablante, daemon=True),
                 threading.Thread(target=self.motor.precargar, daemon=True),
                 threading.Thread(target=self._preparar_apps, args=(cargar_apps,), daemon=True)]
        for h in hilos:
            h.start()
        hilos[0].join()
        hilos[1].join()
        oyente, hablante = cosas["oyente"], cosas["hablante"]
        self.oyente = oyente
        oyente.calibrar()
        hilos[2].join(timeout=90)  # espera a que el cerebro esté cargado en la GPU

        problemas = self.motor.diagnostico()
        for p in problemas:
            print(f"[doctor] {p}")

        semantica = Semantica(self.memoria, self.motor)
        self.trazas = Trazas(self.memoria)
        self.extractor = Extractor(self.memoria, semantica, self.motor)
        self.extractor.start()

        def crear_cerebro():
            return Cerebro(self.memoria, semantica, self.motor, self.trazas, self.usuario_id)

        usuarios = self.memoria.listar_usuarios()
        if usuarios:
            self.usuario_id = usuarios[0]["id"]
            self.cerebro = crear_cerebro()
            print(f"[inicio] listo en {time.time() - t_ini:.1f}s")
            hablante.decir(f"Hola {usuarios[0]['nombre']}, estoy listo.", cache=True)
        else:  # primera vez: se presenta y conoce a la persona por voz
            self.usuario_id = registrar_usuario(self.memoria, oyente, hablante)
            self.cerebro = crear_cerebro()
        if problemas:
            hablante.decir("Ojo, tengo un problema con mi cerebro. Revisa la consola.")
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
        from agents.atajos import intentar_atajo
        from core.onboarding import detectar_cambio_nombre
        from learning.trazas import es_correccion

        if es_correccion(comando):  # «te equivocaste»: lo anotamos para mejorar
            self.trazas.marcar_ultima(self.usuario_id, "fallo")

        nuevo = detectar_cambio_nombre(comando)
        if nuevo:
            self._cambiar_nombre(nuevo, hablante)
            return
        if "calibra" in comando.lower() and "micr" in comando.lower():
            hablante.decir("Quédate en silencio un par de segundos.")
            self.oyente.calibrar(2.0)
            hablante.decir("Listo, micrófono calibrado.")
            return

        # 1) Operativo: órdenes frecuentes resueltas en código
        t0 = time.time()
        respuesta = intentar_atajo(comando)
        if respuesta is not None:
            print(f"[atajo] {respuesta}")
            self.cerebro.registrar_accion(comando, respuesta)
            self.trazas.registrar(self.usuario_id, comando, "atajo", "", respuesta,
                                  (time.time() - t0) * 1000)
            hablante.decir(respuesta)
            return

        # 2) Conversador o Razonador: el modelo
        modo = self.cerebro.elegir_modo(comando)
        if modo == "razonar":
            hablante.decir("Déjame pensarlo un momento.", cache=True)
            self._estado(Estado.PENSANDO)
        respuesta, uso_tools = self.cerebro.responder(comando, modo)
        print(f"[xiro] ({modo}) {respuesta}  ({time.time() - t0:.1f}s)")
        # Las órdenes de acción NO se guardan en el historial de conversación: si el
        # modelo ve "abre X -> Abriendo X" sin herramienta, aprende a decirlo sin hacerlo.
        if not uso_tools:
            self.memoria.guardar_mensaje(self.usuario_id, "user", comando)
            self.memoria.guardar_mensaje(self.usuario_id, "assistant", respuesta)
            if config.MEMORIA_AUTOMATICA:
                self.extractor.encolar(self.usuario_id, comando, respuesta)
        hablante.decir(respuesta)
