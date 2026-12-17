"""Engine: la única capa que habla con Ollama. Si algún día cambias de motor
de inferencia, solo se toca este archivo."""
import threading
import time

import ollama

import config
from intelligence.modelos import elegir_modelo


class Motor:
    def __init__(self):
        self.modelo = elegir_modelo(config.MODELO)
        self.embeddings = config.MODELO_EMBEDDINGS
        self._activos = 0
        self._lock = threading.Lock()

    def chat(self, mensajes, herramientas=None, pensar=False, formato=None,
             opciones=None, fondo=False):
        """Devuelve el mensaje del modelo. fondo=True: tareas internas (memoria)
        que deben ceder el paso a lo que tú pides."""
        opts = {"num_ctx": config.NUM_CTX, "temperature": 0.6 if pensar else 0.5}
        opts.update(opciones or {})
        args = dict(model=self.modelo, messages=mensajes, keep_alive=config.KEEP_ALIVE,
                    options=opts, think=pensar)
        if herramientas:
            args["tools"] = herramientas
        if formato:
            args["format"] = formato
        if not fondo:
            with self._lock:
                self._activos += 1
        try:
            try:
                return ollama.chat(**args).message
            except ollama.ResponseError as e:
                if "think" not in str(e).lower():
                    raise
                args.pop("think")  # este modelo no tiene modo razonar
                return ollama.chat(**args).message
        finally:
            if not fondo:
                with self._lock:
                    self._activos -= 1

    def esperar_libre(self, maximo=120):
        """Las tareas de fondo esperan a que no haya una orden tuya en curso."""
        t0 = time.time()
        while self._activos > 0 and time.time() - t0 < maximo:
            time.sleep(0.3)

    def embed(self, textos):
        """Vectores que representan el significado de cada texto (corre en CPU para
        no quitarle VRAM al modelo principal)."""
        r = ollama.embed(model=self.embeddings, input=list(textos),
                         keep_alive=config.KEEP_ALIVE, options={"num_gpu": 0})
        return r.embeddings

    def precargar(self):
        """Deja los modelos listos al arrancar para que la 1ra respuesta no tarde."""
        try:
            ollama.generate(model=self.modelo, prompt="", keep_alive=config.KEEP_ALIVE,
                            options={"num_ctx": config.NUM_CTX})
        except Exception as e:
            print(f"[motor] No pude precargar {self.modelo}: {e}")
        try:
            self.embed(["hola"])
        except Exception as e:
            print(f"[motor] No pude precargar {self.embeddings}: {e}")

    def diagnostico(self):
        """Lista de problemas (vacía = todo bien)."""
        try:
            instalados = {m.model for m in ollama.list().models}
        except Exception:
            return ["Ollama no responde. Ábrelo, o instálalo desde ollama.com."]

        def esta(nombre):
            return nombre in instalados or (":" not in nombre and f"{nombre}:latest" in instalados)

        return [f"Falta el modelo {n}. Instálalo con: ollama pull {n}"
                for n in (self.modelo, self.embeddings) if not esta(n)]
