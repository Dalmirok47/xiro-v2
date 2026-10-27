"""Xiro v2 - Orbe flotante estilo Jarvis (PySide6).

Estados:
  REPOSO     -> amarillo, respiración lenta
  ESCUCHANDO -> azul, ondas que reaccionan al micrófono
  PENSANDO   -> azul, anillos girando
  HABLANDO   -> azul, pulso según el audio de salida

Demo: teclas 1-4 cambian de estado, clic derecho = menú, arrastra para mover.
Integración: orbe.set_estado(Estado.X) y orbe.set_nivel(0.0-1.0) (thread-safe).
"""
import math
import random
import sys
from enum import Enum

from PySide6.QtCore import QPointF, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QApplication, QMenu, QWidget

AMARILLO = QColor(255, 196, 40)
AZUL = QColor(40, 150, 255)


class Estado(Enum):
    REPOSO = 0
    ESCUCHANDO = 1
    PENSANDO = 2
    HABLANDO = 3


def _lerp(a, b, t):
    return a + (b - a) * t


class Orbe(QWidget):
    estado_cambiado = Signal(object)
    _pedir_estado = Signal(object)
    _pedir_nivel = Signal(float)

    TAM = 280

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(self.TAM, self.TAM)

        self.estado = Estado.REPOSO
        self._color = QColor(AMARILLO)
        self._t = 0.0
        self._nivel = 0.0          # suavizado
        self._nivel_objetivo = 0.0  # entrada real
        self._nivel_externo = False
        self._ondas = []           # progreso 0..1 de cada onda
        self._drag = None

        # Señales para poder llamar desde otros hilos sin congelar la UI
        self._pedir_estado.connect(self._aplicar_estado)
        self._pedir_nivel.connect(self._aplicar_nivel)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)  # ~60 fps

        pantalla = QApplication.primaryScreen().availableGeometry()
        self.move(pantalla.right() - self.TAM - 30, pantalla.bottom() - self.TAM - 30)

    # ---------- API pública (thread-safe) ----------
    def set_estado(self, estado: Estado):
        self._pedir_estado.emit(estado)

    def set_nivel(self, nivel: float):
        self._pedir_nivel.emit(float(nivel))

    # ---------- internos ----------
    @Slot(object)
    def _aplicar_estado(self, estado):
        if estado != self.estado:
            self.estado = estado
            self.estado_cambiado.emit(estado)

    @Slot(float)
    def _aplicar_nivel(self, nivel):
        self._nivel_externo = True
        self._nivel_objetivo = max(0.0, min(1.0, nivel))

    def _nivel_simulado(self):
        # Solo para la demo cuando no hay audio real conectado
        if self.estado in (Estado.ESCUCHANDO, Estado.HABLANDO):
            base = 0.35 + 0.25 * math.sin(self._t * 6)
            return max(0.0, min(1.0, base + random.uniform(-0.15, 0.25)))
        return 0.0

    def _tick(self):
        self._t += 0.016
        objetivo = AMARILLO if self.estado == Estado.REPOSO else AZUL
        k = 0.08  # velocidad de transición de color
        self._color = QColor(
            int(_lerp(self._color.red(), objetivo.red(), k)),
            int(_lerp(self._color.green(), objetivo.green(), k)),
            int(_lerp(self._color.blue(), objetivo.blue(), k)),
        )
        entrada = self._nivel_objetivo if self._nivel_externo else self._nivel_simulado()
        self._nivel = _lerp(self._nivel, entrada, 0.25)

        # Ondas al escuchar
        if self.estado == Estado.ESCUCHANDO and random.random() < 0.03 + self._nivel * 0.08:
            self._ondas.append(0.0)
        self._ondas = [p + 0.012 for p in self._ondas if p < 1.0]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        col = self._color
        t = self._t

        # Radio base según estado
        if self.estado == Estado.REPOSO:
            r = 46 + 3 * math.sin(t * 1.6)
        elif self.estado == Estado.ESCUCHANDO:
            r = 50 + 22 * self._nivel
        elif self.estado == Estado.PENSANDO:
            r = 48 + 2 * math.sin(t * 5)
        else:
            r = 50 + 18 * self._nivel + 2 * math.sin(t * 8)

        # Resplandor exterior
        glow = QRadialGradient(c, r * 2.6)
        g0, g1 = QColor(col), QColor(col)
        g0.setAlpha(110)
        g1.setAlpha(0)
        glow.setColorAt(0.25, g0)
        glow.setColorAt(1.0, g1)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(c, r * 2.6, r * 2.6)

        # Ondas al escuchar
        for prog in self._ondas:
            w = QColor(col)
            w.setAlpha(int(150 * (1 - prog)))
            p.setPen(QPen(w, 2))
            p.setBrush(Qt.NoBrush)
            rr = r + prog * 70
            p.drawEllipse(c, rr, rr)

        # Anillos tipo HUD (giran más rápido al pensar)
        vel = 3.0 if self.estado == Estado.PENSANDO else 0.6
        for i, (rad, span, grosor) in enumerate(((r + 16, 110, 3), (r + 28, 70, 2), (r + 40, 40, 2))):
            ang = (t * vel * (60 + i * 35) * (-1 if i % 2 else 1)) % 360
            a = QColor(col)
            a.setAlpha(200 - i * 50)
            p.setPen(QPen(a, grosor, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            rect_r = rad
            for k in range(3):
                p.drawArc(
                    int(c.x() - rect_r), int(c.y() - rect_r),
                    int(rect_r * 2), int(rect_r * 2),
                    int((ang + k * 120) * 16), int(span * 16),
                )

        # Núcleo
        nuc = QRadialGradient(c - QPointF(r * 0.25, r * 0.25), r * 1.2)
        claro = QColor(
            min(255, col.red() + 120), min(255, col.green() + 90), min(255, col.blue() + 70)
        )
        nuc.setColorAt(0.0, claro)
        nuc.setColorAt(0.55, col)
        oscuro = QColor(col)
        oscuro.setAlpha(230)
        oscuro = oscuro.darker(170)
        nuc.setColorAt(1.0, oscuro)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(nuc))
        p.drawEllipse(c, r, r)
        p.end()

    # ---------- interacción ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _):
        self._drag = None

    def keyPressEvent(self, e):
        mapa = {Qt.Key_1: Estado.REPOSO, Qt.Key_2: Estado.ESCUCHANDO,
                Qt.Key_3: Estado.PENSANDO, Qt.Key_4: Estado.HABLANDO}
        if e.key() in mapa:
            self.set_estado(mapa[e.key()])
        elif e.key() == Qt.Key_Escape:
            QApplication.quit()

    def contextMenuEvent(self, e):
        m = QMenu(self)
        for est in Estado:
            m.addAction(est.name.capitalize(), lambda s=est: self.set_estado(s))
        m.addSeparator()
        m.addAction("Salir", QApplication.quit)
        m.exec(e.globalPos())


if __name__ == "__main__":
    app = QApplication(sys.argv)
    orbe = Orbe()
    orbe.show()
    orbe.setFocus()
    sys.exit(app.exec())