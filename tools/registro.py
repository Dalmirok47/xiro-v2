REGISTRO = {}


def herramienta(funcion=None, *, datos=False):
    """Decorador: registra una función para que el modelo pueda usarla.
    datos=True: devuelve información que el modelo debe usar para armar su respuesta."""
    def registrar(f):
        f.devuelve_datos = datos
        REGISTRO[f.__name__] = f
        return f
    return registrar(funcion) if funcion is not None else registrar


def ejecutar(nombre, argumentos):
    """Ejecuta una herramienta pedida por el modelo y devuelve un texto corto."""
    funcion = REGISTRO.get(nombre)
    if funcion is None:
        return f"No existe la herramienta {nombre}."
    try:
        return str(funcion(**(argumentos or {})))
    except TypeError as e:
        print(f"[tool] {nombre}: argumentos inválidos: {e}")
        return f"No entendí bien los datos para {nombre}."
    except Exception as e:
        print(f"[tool] {nombre} falló: {e}")
        return f"No pude hacer eso, falló {nombre}."
