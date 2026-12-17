"""Aprende solo: después de cada charla, un hilo en segundo plano saca los datos
duraderos que le contaste y los guarda. También resume las charlas viejas."""
import json
import queue
import re
import threading

import config
from core.util import fecha_hoy

ESQUEMA = {
    "type": "object",
    "properties": {"recuerdos": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "texto": {"type": "string"},
            "categoria": {"type": "string",
                          "enum": ["preferencia", "dato", "persona", "trabajo", "tarea", "fecha"]},
            "importancia": {"type": "integer"},
        },
        "required": ["texto"],
    }}},
    "required": ["recuerdos"],
}

PROMPT = (
    "Eres el módulo de memoria de un asistente personal. Del intercambio que te doy, "
    "extrae SOLO hechos duraderos y útiles sobre el usuario: preferencias, datos que él "
    "dijo de sí mismo, personas importantes y su relación con él, proyectos, trabajo, "
    "fechas y compromisos, rutinas, herramientas que usa y decisiones. "
    "Escribe cada hecho como una frase corta en tercera persona (por ejemplo «Tiene una "
    "reunión el viernes 21 de noviembre» o «Prefiere programar con VS Code»); si dijo una "
    "fecha relativa como «el viernes», conviértela en fecha completa usando el día de hoy. "
    "NO guardes saludos, preguntas generales, órdenes puntuales (abrir una app, subir el "
    "volumen) ni nada que dijo el asistente por su cuenta. Nunca guardes contraseñas, "
    "números de tarjeta ni documentos de identidad. importancia va de 1 a 5. "
    "Si no hay nada duradero, devuelve la lista vacía."
)

PROMPT_RESUMEN = (
    "Actualiza el resumen de las charlas entre un usuario y su asistente. Une el resumen "
    "previo con la conversación nueva y escribe un único resumen de máximo 8 líneas con "
    "lo importante y duradero (temas, decisiones, pendientes). Responde solo con el texto "
    "del resumen, en español."
)


class Extractor(threading.Thread):
    def __init__(self, memoria, semantica, motor):
        super().__init__(daemon=True)
        self.memoria = memoria
        self.semantica = semantica
        self.motor = motor
        self.cola = queue.Queue()

    def encolar(self, usuario_id, entrada, salida):
        if len(entrada.split()) >= 5:  # las frases muy cortas casi nunca traen datos
            self.cola.put((usuario_id, entrada, salida))

    def run(self):
        while True:
            usuario_id, entrada, salida = self.cola.get()
            try:
                self.motor.esperar_libre()  # cede el paso a lo que el usuario pida
                self._extraer(usuario_id, entrada, salida)
                self._resumir_si_toca(usuario_id)
            except Exception as e:
                print(f"[memoria] No pude aprender de esa charla: {e}")

    def _extraer(self, usuario_id, entrada, salida):
        msg = self.motor.chat(
            [{"role": "system", "content": f"{PROMPT}\n{fecha_hoy()}"},
             {"role": "user", "content": f"Usuario: {entrada}\nAsistente: {salida}"}],
            formato=ESQUEMA, fondo=True, opciones={"temperature": 0.1})
        for r in self._leer_json(msg.content).get("recuerdos", [])[:5]:
            texto = " ".join(str(r.get("texto", "")).split())
            if not 8 <= len(texto) <= 240:
                continue
            try:
                importancia = int(r.get("importancia", 3))
            except (TypeError, ValueError):
                importancia = 3
            rid, duplicado = self.semantica.recordar(
                usuario_id, texto, str(r.get("categoria", "dato")), importancia)
            if rid:
                print(f"[memoria] + {texto}")

    @staticmethod
    def _leer_json(texto):
        try:
            return json.loads(texto or "{}")
        except ValueError:
            m = re.search(r"\{.*\}", texto or "", re.S)
            try:
                return json.loads(m.group(0)) if m else {}
            except ValueError:
                return {}

    def _resumir_si_toca(self, usuario_id):
        previo, hasta = self.memoria.obtener_resumen(usuario_id)
        nuevos = self.memoria.mensajes_despues(usuario_id, hasta)
        if len(nuevos) < config.RESUMEN_CADA + config.HISTORIAL:
            return
        porcion = nuevos[:-config.HISTORIAL][:40]  # lo reciente se queda como historial
        charla = "\n".join(f"{'Usuario' if rol == 'user' else 'Asistente'}: {t}"
                           for _, rol, t in porcion)
        msg = self.motor.chat(
            [{"role": "system", "content": PROMPT_RESUMEN},
             {"role": "user", "content": f"Resumen previo:\n{previo or '(ninguno)'}\n\n"
                                         f"Conversación nueva:\n{charla}"}],
            fondo=True, opciones={"temperature": 0.2})
        texto = (msg.content or "").strip()
        if texto:
            self.memoria.guardar_resumen(usuario_id, texto, porcion[-1][0])
            print("[memoria] Resumí las charlas anteriores.")
