"""Memoria por significado: guarda recuerdos y los encuentra aunque uses otras palabras.
Si los embeddings fallan, busca por palabras para que la memoria nunca se caiga."""
import re
import time

import numpy as np

import config
from core.util import normalizar

_PARADAS = {"para", "como", "pero", "esta", "este", "esto", "esos", "esas", "tiene", "tengo",
            "sobre", "entre", "desde", "hasta", "porque", "cuando", "donde", "quien", "algo",
            "mucho", "muy", "tambien", "ahora", "siempre", "nunca", "usuario", "dijo", "que"}


def _palabras(texto):
    return {p for p in re.findall(r"[a-z0-9]+", normalizar(texto))
            if len(p) > 3 and p not in _PARADAS}


class Semantica:
    def __init__(self, memoria, motor):
        self.memoria = memoria
        self.motor = motor
        self._sin_embeddings_hasta = 0.0

    # ---------- embeddings ----------
    def _vectores(self, textos):
        """Matriz normalizada (una fila por texto) o None si no hay embeddings."""
        if time.time() < self._sin_embeddings_hasta:
            return None
        try:
            v = np.asarray(self.motor.embed(textos), dtype=np.float32)
            if v.ndim != 2 or len(v) != len(textos):
                return None
            norma = np.linalg.norm(v, axis=1, keepdims=True)
            norma[norma == 0] = 1.0
            return v / norma
        except Exception as e:
            print(f"[memoria] Sin embeddings ({e}); busco por palabras un rato.")
            self._sin_embeddings_hasta = time.time() + 60
            return None

    def _indexar_pendientes(self, usuario_id):
        pendientes = self.memoria.recuerdos_sin_embedding(usuario_id)
        if not pendientes:
            return
        v = self._vectores([t for _, t in pendientes])
        if v is None:
            return
        for (rid, _), vec in zip(pendientes, v):
            self.memoria.poner_embedding(rid, vec.tobytes())

    def _matriz(self, usuario_id):
        filas = self.memoria.recuerdos_con_embedding(usuario_id)
        if not filas:
            return [], None
        try:
            return filas, np.stack([np.frombuffer(f[3], dtype=np.float32) for f in filas])
        except ValueError:  # vectores de tamaños distintos: cambiaste el modelo de embeddings
            self.memoria.limpiar_embeddings(usuario_id)
            return [], None

    # ---------- guardar ----------
    def recordar(self, usuario_id, texto, categoria="dato", importancia=3):
        """Devuelve (id, es_duplicado)."""
        texto = " ".join(str(texto).split())
        if not texto:
            return None, False
        vec = self._vectores([texto])
        if vec is not None:
            self._indexar_pendientes(usuario_id)
            _, mat = self._matriz(usuario_id)
            if mat is not None and mat.shape[1] == vec.shape[1]:
                if float(np.max(mat @ vec[0])) >= config.UMBRAL_DUPLICADO:
                    return None, True
            return self.memoria.guardar_recuerdo(
                usuario_id, texto, categoria, importancia, vec[0].tobytes()), False
        nuevas = _palabras(texto)  # sin embeddings: duplicado si casi todas las palabras coinciden
        for existente in self.memoria.listar_hechos(usuario_id):
            viejas = _palabras(existente)
            if nuevas and viejas and len(nuevas & viejas) / len(nuevas | viejas) >= 0.8:
                return None, True
        return self.memoria.guardar_recuerdo(usuario_id, texto, categoria, importancia), False

    # ---------- buscar ----------
    def buscar(self, usuario_id, consulta, k=None, umbral=None, umbral_palabras=0.3):
        """Devuelve [(id, texto, puntaje)] de los recuerdos más parecidos a la consulta."""
        k = k or config.RECUERDOS_POR_CONSULTA
        umbral = config.UMBRAL_RECUERDO if umbral is None else umbral
        self._indexar_pendientes(usuario_id)
        vec = self._vectores([consulta])
        if vec is not None:
            filas, mat = self._matriz(usuario_id)
            if mat is not None and mat.shape[1] == vec.shape[1]:
                importancia = np.array([f[2] for f in filas], dtype=np.float32)
                puntos = mat @ vec[0] + 0.03 * (importancia - 3)
                orden = np.argsort(-puntos)[:k]
                res = [(filas[i][0], filas[i][1], float(puntos[i]))
                       for i in orden if puntos[i] >= umbral]
                self.memoria.marcar_uso([r[0] for r in res])
                return res
        return self._buscar_palabras(usuario_id, consulta, k, umbral_palabras)

    def _buscar_palabras(self, usuario_id, consulta, k, corte):
        q = _palabras(consulta)
        if not q:
            return []
        res = []
        for rid, texto, *_ in self._todos(usuario_id):
            p = len(q & _palabras(texto)) / len(q)
            if p >= corte:
                res.append((rid, texto, p))
        res.sort(key=lambda r: -r[2])
        return res[:k]

    def _todos(self, usuario_id):
        with self.memoria._lock:
            filas = self.memoria.con.execute(
                "SELECT id, texto FROM recuerdos WHERE usuario_id = ?", (usuario_id,)).fetchall()
        return [(f["id"], f["texto"]) for f in filas]

    # ---------- olvidar ----------
    def olvidar(self, usuario_id, tema):
        """Borra el recuerdo que más se parezca al tema. Devuelve su texto, o None."""
        res = self.buscar(usuario_id, tema, k=1, umbral=config.UMBRAL_OLVIDAR, umbral_palabras=0.5)
        if not res:
            return None
        self.memoria.borrar_recuerdo(res[0][0])
        return res[0][1]
