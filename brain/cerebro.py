import ollama

from tools import REGISTRO, contexto, ejecutar

MODELO = "qwen2.5:7b"   # si va lento o te falta VRAM: "qwen2.5:3b"
MAX_RONDAS = 4          # máximo de herramientas encadenadas por orden
MANTENER = "30m"        # tiempo que el modelo se queda cargado en la GPU

_DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
_MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
          "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

REGLAS = (
    "Tu respuesta se lee en voz alta: responde en español, en 1 o 2 frases cortas, "
    "sin markdown, sin listas y sin emojis. "
    "Para acciones en el PC (abrir apps o páginas, volumen, música, capturas, ventanas) "
    "usa SIEMPRE las herramientas; nunca digas que hiciste algo sin llamarlas. "
    "Si el usuario te pide recordar algo, usa la herramienta recordar. "
    "Si no sabes algo o no estás seguro, dilo con honestidad en vez de inventar."
)


class Cerebro:
    def __init__(self, memoria, usuario_id):
        self.memoria = memoria
        self.usuario_id = usuario_id
        contexto.memoria = memoria
        contexto.usuario_id = usuario_id

    def precargar(self):
        """Carga el modelo en la GPU al arrancar, para que la 1ra respuesta no tarde."""
        try:
            ollama.generate(model=MODELO, prompt="", keep_alive=MANTENER)
        except Exception as e:
            print(f"[cerebro] No pude precargar {MODELO}: {e}")

    def _sistema(self):
        from datetime import datetime
        ahora = datetime.now()
        fecha = (f"Hoy es {_DIAS[ahora.weekday()]} {ahora.day} de "
                 f"{_MESES[ahora.month - 1]} de {ahora.year}, son las {ahora:%H:%M}.")
        return f"{self.memoria.construir_prompt(self.usuario_id)}\n{fecha}\n{REGLAS}"

    def responder(self, texto):
        """Devuelve (respuesta, uso_herramientas)."""
        uso_tools = False
        mensajes = [{"role": "system", "content": self._sistema()}]
        mensajes += self.memoria.ultimos_mensajes(self.usuario_id, 10)
        mensajes.append({"role": "user", "content": texto})

        try:
            for _ in range(MAX_RONDAS):
                r = ollama.chat(model=MODELO, messages=mensajes, keep_alive=MANTENER,
                                tools=list(REGISTRO.values()),
                                options={"temperature": 0.3})
                msg = r.message
                mensajes.append(msg)
                if not msg.tool_calls:
                    return ((msg.content or "").strip() or "Listo."), uso_tools
                uso_tools = True
                for llamada in msg.tool_calls:
                    nombre = llamada.function.name
                    args = dict(llamada.function.arguments or {})
                    resultado = ejecutar(nombre, args)
                    print(f"[tool] {nombre}({args}) -> {resultado}")
                    mensajes.append({"role": "tool", "tool_name": nombre,
                                     "content": resultado})
            return "No pude completar esa orden.", uso_tools
        except Exception as e:
            print(f"[cerebro] Error: {e}")
            return "No puedo conectarme con mi cerebro. Revisa que Ollama esté abierto.", uso_tools