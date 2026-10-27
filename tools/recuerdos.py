from tools import contexto
from tools.registro import herramienta


@herramienta
def recordar(dato: str) -> str:
    """Guarda en la memoria permanente algo que el usuario pidió recordar
    (una fecha, un dato, una preferencia, una tarea pendiente).

    Args:
        dato: Lo que hay que recordar, escrito como una frase completa.
    """
    contexto.memoria.guardar_hecho(contexto.usuario_id, dato)
    return "Guardado."