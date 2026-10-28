import os
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

import sys

from PySide6.QtWidgets import QApplication

from core.asistente import Asistente
from core.bus import bus
from memory.store import Memoria
from ui.orb import Orbe


def main():
    app = QApplication(sys.argv)
    orbe = Orbe()
    bus.suscribir("estado", orbe.set_estado)
    bus.suscribir("nivel", orbe.set_nivel)
    orbe.show()

    # El usuario se registra por voz la primera vez; nada queda fijo en el código
    Asistente(Memoria()).start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()