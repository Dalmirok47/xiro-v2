"""Agentes: el Orquestador decide cómo resolver cada cosa que dices.

  1) Operativo   (atajos.py)     órdenes frecuentes, en código: instantáneo
  2) Conversador (modo rápido)   charla y acciones sencillas con el modelo
  3) Razonador   (modo razonar)  piensa antes de responder y encadena pasos
"""
import re
import time
from collections import deque

import config
from core.util import fecha_hoy, normalizar
from tools import REGISTRO, contexto, ejecutar

# Frases que indican que la pregunta merece pensarla con calma
_PISTAS_RAZONAR = (
    "por que", "explica", "explicame", "razona", "compara", "diferencia entre", "ventajas",
    "desventajas", "analiza", "calcula", "cuanto es", "resuelve", "como funciona",
    "que opinas", "piensa", "paso a paso", "ayudame a decidir", "ayudame a planear",
    "planifica", "estrategia", "conviene", "mejor opcion", "pros y contras", "depura",
    "por que falla", "que me recomiendas", "como puedo mejorar",
)

# Si el modelo dice que hizo algo sin usar ninguna herramienta, no lo creemos
_AFIRMA_ACCION = re.compile(
    r"\b(reproduciendo|reproduzco|abriendo|abro|buscando|pongo|poniendo|subiendo|bajando|"
    r"pausando|aqu[ií] la tienes)\b", re.IGNORECASE)

REGLAS = (
    "Eres una asistente conversacional cercana y natural, como una persona: charlas, "
    "respondes con conocimiento real sobre cualquier tema, explicas, ayudas a razonar, "
    "redactas y das tu opinión cuando te la piden. "
    "Si te saludan o te preguntan cómo estás, responde como lo haría una persona y "
    "devuelve la pregunta. Usa el nombre del usuario con naturalidad, sin abusar. "
    "Tienes memoria: usa los recuerdos del usuario cuando vengan al caso, sin recitarlos. "
    "Tu respuesta se lee en voz alta: habla en español natural, sin markdown, sin listas "
    "y sin emojis. Sé breve: normalmente 1 a 3 frases. "
    "Para acciones en el PC (abrir apps o páginas, volumen, música, capturas, ventanas, "
    "rutinas) usa SIEMPRE las herramientas; nunca digas que hiciste algo sin llamarlas. "
    "Para poner a sonar una canción concreta usa reproducir_en_youtube. Spotify no permite "
    "reproducir una canción específica desde aquí: si piden Spotify, usa buscar_en_spotify "
    "y avisa que solo se abre la búsqueda. "
    "Si te piden recordar algo, usa recordar; si preguntan qué sabes o recuerdas de algo, "
    "usa consultar_memoria; si cambian a qué se dedican o cómo quieren que les ayudes, usa "
    "actualizar_perfil. "
    "Si no sabes algo o no estás segura, dilo con honestidad en vez de inventar."
)

REGLAS_RAZONAR = (
    " Razona con calma antes de responder. Si el problema tiene varios pasos, resuélvelo "
    "paso a paso y comprueba tu resultado. Tu respuesta final debe sonar bien en voz alta: "
    "máximo unas 5 frases, sin listas ni símbolos; si la explicación completa es más larga, "
    "da lo esencial y ofrece seguir."
)


def _limpiar(texto):
    """Quita restos de razonamiento y símbolos que suenan mal al leerlos en voz alta."""
    texto = re.sub(r"<think>.*?</think>", "", texto or "", flags=re.S)
    texto = re.sub(r"[*_`#]+", "", texto)
    return " ".join(texto.split())


class Cerebro:
    def __init__(self, memoria, semantica, motor, trazas, usuario_id):
        self.memoria = memoria
        self.semantica = semantica
        self.motor = motor
        self.trazas = trazas
        self.usuario_id = usuario_id
        contexto.memoria = memoria
        contexto.semantica = semantica
        contexto.usuario_id = usuario_id
        self.acciones = deque(maxlen=6)  # lo último que hiciste en el PC (solo esta sesión)

    def registrar_accion(self, pedido, resultado):
        self.acciones.append(f"Pidió «{pedido}» y respondiste: {resultado}")

    def elegir_modo(self, texto):
        """'rapido' para charla y acciones; 'razonar' para preguntas que piden pensar."""
        t = normalizar(texto)
        if re.search(r"\b(rapido|rapidito)\b", t) and "piensa" not in t:
            return "rapido"
        if any(p in t for p in _PISTAS_RAZONAR) or len(t.split()) >= 18:
            return "razonar"
        return "rapido"

    def _sistema(self, texto, modo):
        recuerdos = []
        if len(texto.split()) >= 3:
            try:
                recuerdos = [t for _, t, _ in self.semantica.buscar(self.usuario_id, texto)]
            except Exception as e:
                print(f"[memoria] No pude buscar recuerdos: {e}")
        resumen = self.memoria.obtener_resumen(self.usuario_id)[0]
        prompt = self.memoria.construir_prompt(self.usuario_id, recuerdos, resumen)
        acciones = ""
        if self.acciones:
            acciones = ("\nAcciones recientes que ejecutaste en el PC (si el usuario se refiere a "
                        "ellas, por ejemplo «la que te pedí», úsalas):\n- " + "\n- ".join(self.acciones))
        reglas = REGLAS + (REGLAS_RAZONAR if modo == "razonar" else "")
        return f"{prompt}\n{fecha_hoy()}{acciones}\n{reglas}"

    def responder(self, texto, modo=None):
        """Devuelve (respuesta, uso_herramientas)."""
        modo = modo or self.elegir_modo(texto)
        t0 = time.time()
        usadas, resultados, respuesta, resultado = [], [], None, "ok"
        try:
            mensajes = [{"role": "system", "content": self._sistema(texto, modo)}]
            mensajes += self.memoria.ultimos_mensajes(self.usuario_id, config.HISTORIAL)
            mensajes.append({"role": "user", "content": texto})
            herramientas = list(REGISTRO.values())

            for _ in range(config.MAX_PASOS):
                msg = self.motor.chat(mensajes, herramientas, pensar=(modo == "razonar"))
                llamadas = msg.tool_calls or []
                if not llamadas:
                    respuesta = _limpiar(msg.content)
                    break
                mensajes.append(msg)
                resultados, nombres = [], []
                for llamada in llamadas:
                    nombre = llamada.function.name
                    args = dict(llamada.function.arguments or {})
                    salida = ejecutar(nombre, args)
                    print(f"[tool] {nombre}({args}) -> {salida}")
                    nombres.append(nombre)
                    resultados.append(salida)
                    mensajes.append({"role": "tool", "tool_name": nombre, "content": salida})
                usadas += nombres
                # Acciones simples: respondemos con el resultado y nos ahorramos otra
                # llamada al modelo. Si razona o la herramienta trae datos, el modelo sigue.
                necesita_modelo = modo == "razonar" or any(
                    getattr(REGISTRO.get(n), "devuelve_datos", False) for n in nombres)
                if not necesita_modelo:
                    respuesta = " ".join(resultados)
                    break
            if respuesta is None:
                respuesta = " ".join(resultados) or "No pude completar esa orden."
        except Exception as e:
            print(f"[cerebro] Error: {e}")
            respuesta = "No puedo conectarme con mi cerebro. Revisa que Ollama esté abierto."
            resultado = "error"

        if resultado == "ok" and not usadas:
            if _AFIRMA_ACCION.search(respuesta):
                print(f"[cerebro] Dijo que hizo algo sin usar herramientas: {respuesta}")
                respuesta = "No ejecuté ninguna acción. Dímelo de nuevo, más corto."
                resultado = "fallo"
            elif not respuesta:
                respuesta = "Dime."
        if usadas:
            self.registrar_accion(texto, respuesta)
        self.trazas.registrar(self.usuario_id, texto, modo, ",".join(usadas), respuesta,
                              (time.time() - t0) * 1000, resultado)
        return respuesta, bool(usadas)
