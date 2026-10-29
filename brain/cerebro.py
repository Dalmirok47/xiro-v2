import re
from collections import deque

import ollama

from tools import REGISTRO, contexto, ejecutar

MODELO = "qwen2.5:7b"   # más rápido pero menos listo: "qwen2.5:3b"
MANTENER = "30m"        # tiempo que el modelo se queda cargado en la GPU
HISTORIAL = 12          # mensajes recientes que recuerda en la conversación

_DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
_MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
          "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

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
    "Tu respuesta se lee en voz alta: habla en español natural, sin markdown, sin listas "
    "y sin emojis. Sé breve: normalmente 1 a 3 frases; solo te extiendes si te piden "
    "una explicación detallada. "
    "Para acciones en el PC (abrir apps o páginas, volumen, música, capturas, ventanas) "
    "usa SIEMPRE las herramientas; nunca digas que hiciste algo sin llamarlas. "
    "Para poner a sonar una canción concreta usa reproducir_en_youtube. Spotify no permite "
    "reproducir una canción específica desde aquí: si piden Spotify, usa buscar_en_spotify "
    "y avisa que solo se abre la búsqueda. "
    "Si te piden recordar algo, usa recordar; si cambian su nombre, a qué se dedican o "
    "cómo quieren que les ayudes, usa actualizar_perfil. "
    "Si no sabes algo o no estás segura, dilo con honestidad en vez de inventar."
)


def precargar():
    """Carga el modelo en la GPU al arrancar, para que la 1ra respuesta no tarde."""
    try:
        ollama.generate(model=MODELO, prompt="", keep_alive=MANTENER)
    except Exception as e:
        print(f"[cerebro] No pude precargar {MODELO}: {e}")


class Cerebro:
    def __init__(self, memoria, usuario_id):
        self.memoria = memoria
        self.usuario_id = usuario_id
        contexto.memoria = memoria
        contexto.usuario_id = usuario_id
        self.acciones = deque(maxlen=6)  # lo último que hiciste en el PC (solo esta sesión)

    def registrar_accion(self, pedido, resultado):
        self.acciones.append(f"Pidió «{pedido}» y respondiste: {resultado}")

    def _sistema(self):
        from datetime import datetime
        ahora = datetime.now()
        fecha = (f"Hoy es {_DIAS[ahora.weekday()]} {ahora.day} de "
                 f"{_MESES[ahora.month - 1]} de {ahora.year}, son las {ahora:%H:%M}.")
        recientes = ""
        if self.acciones:
            recientes = ("\nAcciones recientes que ejecutaste en el PC (si el usuario se refiere a "
                         "ellas, por ejemplo «la que te pedí», úsalas):\n- "
                         + "\n- ".join(self.acciones))
        return f"{self.memoria.construir_prompt(self.usuario_id)}\n{fecha}{recientes}\n{REGLAS}"

    def responder(self, texto):
        """Devuelve (respuesta, uso_herramientas)."""
        mensajes = [{"role": "system", "content": self._sistema()}]
        mensajes += self.memoria.ultimos_mensajes(self.usuario_id, HISTORIAL)
        mensajes.append({"role": "user", "content": texto})

        try:
            r = ollama.chat(model=MODELO, messages=mensajes, keep_alive=MANTENER,
                            tools=list(REGISTRO.values()),
                            options={"temperature": 0.5})
            msg = r.message
            if not msg.tool_calls:
                contenido = (msg.content or "").strip()
                if _AFIRMA_ACCION.search(contenido):
                    print(f"[cerebro] Dijo que hizo algo sin usar herramientas: {contenido}")
                    return "No ejecuté ninguna acción. Dímelo de nuevo, más corto.", False
                return contenido or "Dime.", False

            # Acciones: ejecutamos y respondemos directo con el resultado de la
            # herramienta. Nos ahorra una segunda llamada al modelo (~1 s menos).
            resultados = []
            for llamada in msg.tool_calls:
                nombre = llamada.function.name
                args = dict(llamada.function.arguments or {})
                resultado = ejecutar(nombre, args)
                print(f"[tool] {nombre}({args}) -> {resultado}")
                resultados.append(resultado)
            respuesta = " ".join(resultados)
            self.registrar_accion(texto, respuesta)
            return respuesta, True
        except Exception as e:
            print(f"[cerebro] Error: {e}")
            return "No puedo conectarme con mi cerebro. Revisa que Ollama esté abierto.", False