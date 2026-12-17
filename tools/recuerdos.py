from tools import contexto
from tools.registro import herramienta


@herramienta
def recordar(dato: str) -> str:
    """Guarda en la memoria permanente algo que el usuario pidió recordar
    (una fecha, un dato, una preferencia, una tarea pendiente).

    Args:
        dato: Lo que hay que recordar, escrito como una frase completa.
    """
    _, duplicado = contexto.semantica.recordar(
        contexto.usuario_id, dato, categoria="pedido", importancia=4)
    return "Ya lo tenía anotado." if duplicado else "Listo, lo recordaré."


@herramienta
def olvidar(tema: str) -> str:
    """Borra de la memoria el recuerdo que más se parezca a un tema.
    Úsala cuando el usuario pida olvidar o borrar algo que le recuerdas.

    Args:
        tema: De qué trata el recuerdo que hay que olvidar.
    """
    texto = contexto.semantica.olvidar(contexto.usuario_id, tema)
    return f"Listo, olvidé: {texto}" if texto else "No encontré nada parecido en mi memoria."


@herramienta(datos=True)
def consultar_memoria(tema: str) -> str:
    """Busca en la memoria todo lo que se sabe del usuario sobre un tema
    (úsala cuando pregunte qué sabes o qué recuerdas de algo).

    Args:
        tema: El tema a buscar, por ejemplo "mi trabajo" o "reuniones".
    """
    encontrados = contexto.semantica.buscar(contexto.usuario_id, tema, k=8, umbral=0.30)
    if not encontrados:
        return "No tengo nada guardado sobre eso."
    return "Recuerdos: " + " | ".join(t for _, t, _ in encontrados)
