import sys
from datetime import datetime

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from core.bus import bus
from core.estados import Estado
from memory.store import Memoria
from ui.orb import Orbe


def main():
    app = QApplication(sys.argv)
    orbe = Orbe()
    bus.suscribir("estado", orbe.set_estado)
    orbe.show()

    # --- Memoria: persiste aunque cierres y abras el programa ---
    memoria = Memoria()
    if not memoria.listar_usuarios():
        memoria.crear_usuario("Demo", "pruebas", "casual", "Responde corto y directo")
    usuario = memoria.listar_usuarios()[0]
    memoria.guardar_hecho(usuario["id"], f"Arranque a las {datetime.now():%H:%M:%S}")
    print(memoria.construir_prompt(usuario["id"]))

    # --- Demo del ciclo de estados ---
    for ms, est in ((2000, Estado.ESCUCHANDO), (5000, Estado.PENSANDO),
                    (7500, Estado.HABLANDO), (10500, Estado.REPOSO)):
        QTimer.singleShot(ms, lambda e=est: bus.emitir("estado", e))

    sys.exit(app.exec())


if __name__ == "__main__":
    main()