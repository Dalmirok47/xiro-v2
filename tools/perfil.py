from tools import contexto
from tools.registro import herramienta

_CAMPOS = ("nombre", "profesion", "tono", "instrucciones")


@herramienta
def actualizar_perfil(campo: str, valor: str) -> str:
    """Actualiza datos del perfil del usuario: su nombre, a qué se dedica, cómo prefiere
    que le hable, o instrucciones permanentes sobre cómo ayudarle en su trabajo.

    Args:
        campo: "nombre", "profesion", "tono" o "instrucciones".
        valor: El nuevo valor, escrito como texto.
    """
    campo = str(campo).lower().strip()
    valor = str(valor).strip()
    if campo not in _CAMPOS or not valor:
        return "No pude actualizar el perfil: campo o valor no válido."
    if campo == "instrucciones":  # se suman a las anteriores en vez de borrarlas
        actual = contexto.memoria.obtener_usuario(contexto.usuario_id)["instrucciones"]
        valor = f"{actual}; {valor}" if actual else valor
    contexto.memoria.actualizar_usuario(contexto.usuario_id, campo, valor)
    return "Listo, perfil actualizado."