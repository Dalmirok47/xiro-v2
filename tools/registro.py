REGISTRO = {}


def herramienta(funcion):
    """Decorador: registra una función para que el modelo pueda usarla."""
    REGISTRO[funcion.__name__] = funcion
    return funcion


def ejecutar(nombre, argumentos):
    """Ejecuta una herramienta pedida por el modelo y devuelve un texto corto."""
    funcion = REGISTRO.get(nombre)
    if funcion is None:
        return f"No existe la herramienta {nombre}."
    try:
        return str(funcion(**(argumentos or {})))
    except TypeError as e:
        return f"Argumentos inválidos: {e}"
    except Exception as e:
        return f"Error al ejecutar {nombre}: {e}"