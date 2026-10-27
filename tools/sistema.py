from datetime import datetime
from pathlib import Path

from tools.registro import herramienta


@herramienta
def volumen(accion: str, veces: int = 5) -> str:
    """Controla el volumen del PC.

    Args:
        accion: "subir", "bajar" o "silenciar".
        veces: Cuántos pasos subir o bajar (cada paso es un 2%). Por defecto 5.
    """
    import pyautogui

    teclas = {"subir": "volumeup", "bajar": "volumedown", "silenciar": "volumemute"}
    tecla = teclas.get(str(accion).lower())
    if tecla is None:
        return "Acción no válida. Usa subir, bajar o silenciar."
    try:
        pasos = max(1, min(50, int(veces)))
    except (TypeError, ValueError):
        pasos = 5
    pyautogui.press(tecla, presses=1 if tecla == "volumemute" else pasos)
    return "Listo."


@herramienta
def multimedia(accion: str) -> str:
    """Controla la reproducción de música o video (pausar, reanudar, cambiar pista).

    Args:
        accion: "pausar", "reproducir", "siguiente" o "anterior".
    """
    import pyautogui

    teclas = {"pausar": "playpause", "reproducir": "playpause", "reanudar": "playpause",
              "siguiente": "nexttrack", "anterior": "prevtrack"}
    tecla = teclas.get(str(accion).lower())
    if tecla is None:
        return "Acción no válida. Usa pausar, reproducir, siguiente o anterior."
    pyautogui.press(tecla)
    return "Listo."


@herramienta
def captura_pantalla() -> str:
    """Toma una captura de pantalla y la guarda en la carpeta Imágenes."""
    import pyautogui

    carpeta = Path.home() / "Pictures" / "Capturas Xiro"
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"captura_{datetime.now():%Y%m%d_%H%M%S}.png"
    pyautogui.screenshot().save(ruta)
    return "Captura guardada en Imágenes, carpeta Capturas Xiro."


@herramienta
def ventana(accion: str) -> str:
    """Controla la ventana activa o cambia entre ventanas.

    Args:
        accion: "cerrar", "minimizar", "maximizar" o "cambiar" (como Alt+Tab).
    """
    import pyautogui
    import pygetwindow as gw

    accion = str(accion).lower()
    if accion == "cambiar":
        pyautogui.hotkey("alt", "tab")
        return "Listo."
    activa = gw.getActiveWindow()
    if activa is None:
        return "No hay ninguna ventana activa."
    if accion == "minimizar":
        activa.minimize()
    elif accion == "maximizar":
        activa.maximize()
    elif accion == "cerrar":
        activa.close()  # la app puede preguntar si guardar cambios
    else:
        return "Acción no válida. Usa cerrar, minimizar, maximizar o cambiar."
    return "Listo."