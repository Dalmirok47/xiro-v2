"""Ajustes de Xiro. Cambia aquí lo que quieras sin tocar el resto del código."""

# --- Intelligence / Engine (el modelo) ---
MODELO = None                 # None = elige solo según tu GPU. O fuerza uno: "qwen3:8b", "qwen3:4b"
MODELO_EMBEDDINGS = "bge-m3"  # entiende el significado de las frases (para la memoria)
KEEP_ALIVE = "30m"            # cuánto tiempo se queda el modelo cargado
NUM_CTX = 6144                # memoria de trabajo del modelo (más = más VRAM; si va lento, baja a 4096)

# --- Agentes ---
HISTORIAL = 10                # mensajes recientes que se le pasan al modelo
MAX_PASOS = 5                 # herramientas encadenadas por orden (modo razonar)

# --- Memoria ---
MEMORIA_AUTOMATICA = True     # True: Xiro aprende solo de lo que le cuentas.
                              # False: solo guarda cuando dices «recuerda...»
RECUERDOS_POR_CONSULTA = 5    # cuántos recuerdos relevantes se le pasan al modelo
UMBRAL_RECUERDO = 0.40        # qué tan parecido debe ser un recuerdo para usarlo
UMBRAL_DUPLICADO = 0.88       # por encima de esto se considera el mismo recuerdo
UMBRAL_OLVIDAR = 0.55         # qué tan parecido debe ser para borrarlo con «olvida...»
RESUMEN_CADA = 24             # mensajes nuevos antes de resumir la charla vieja
