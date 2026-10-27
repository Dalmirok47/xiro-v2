from collections import defaultdict
from threading import Lock


class Bus:
    """Bus de eventos simple: bus.emitir("estado", Estado.ESCUCHANDO)"""

    def __init__(self):
        self._subs = defaultdict(list)
        self._lock = Lock()

    def suscribir(self, evento, funcion):
        with self._lock:
            self._subs[evento].append(funcion)

    def emitir(self, evento, dato=None):
        with self._lock:
            funciones = list(self._subs[evento])
        for f in funciones:
            f(dato)


bus = Bus()