import json
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

CAMPOS_PERFIL = ("nombre", "profesion", "tono", "instrucciones")

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT UNIQUE NOT NULL,
    profesion TEXT DEFAULT '',
    tono TEXT DEFAULT '',
    instrucciones TEXT DEFAULT '',
    creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recuerdos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL,
    texto TEXT NOT NULL,
    categoria TEXT DEFAULT 'dato',
    importancia INTEGER DEFAULT 3,
    embedding BLOB,
    creado TEXT NOT NULL,
    ultimo_uso TEXT,
    usos INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS mensajes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL,
    rol TEXT NOT NULL,
    texto TEXT NOT NULL,
    creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS resumenes (
    usuario_id INTEGER PRIMARY KEY,
    texto TEXT NOT NULL,
    hasta_id INTEGER NOT NULL,
    actualizado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rutinas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL,
    nombre TEXT NOT NULL,
    pasos TEXT NOT NULL,
    creado TEXT NOT NULL,
    UNIQUE(usuario_id, nombre)
);
"""


def carpeta_datos() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    ruta = Path(base) / "Xiro"
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


class Memoria:
    """Todo lo que Xiro guarda, en un solo archivo SQLite por persona (en su PC)."""

    def __init__(self, ruta_db=None):
        self.ruta = Path(ruta_db) if ruta_db else carpeta_datos() / "xiro.db"
        self._lock = threading.RLock()  # varios hilos usan la misma base
        self.con = sqlite3.connect(self.ruta, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        with self._lock:
            self.con.executescript(_ESQUEMA)
            self._migrar_hechos()
            self.con.commit()

    def _migrar_hechos(self):
        """Versiones anteriores guardaban los recuerdos en la tabla 'hechos'."""
        tablas = {r[0] for r in self.con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "hechos" in tablas and self.con.execute("SELECT COUNT(*) FROM recuerdos").fetchone()[0] == 0:
            self.con.execute(
                "INSERT INTO recuerdos (usuario_id, texto, categoria, importancia, creado) "
                "SELECT usuario_id, texto, 'dato', 3, creado FROM hechos")

    @staticmethod
    def _ahora():
        return datetime.now().isoformat(timespec="seconds")

    # ---------- usuarios ----------
    def crear_usuario(self, nombre, profesion="", tono="", instrucciones=""):
        with self._lock:
            cur = self.con.execute(
                "INSERT INTO usuarios (nombre, profesion, tono, instrucciones, creado) "
                "VALUES (?, ?, ?, ?, ?)",
                (nombre, profesion, tono, instrucciones, self._ahora()))
            self.con.commit()
            return cur.lastrowid

    def actualizar_usuario(self, usuario_id, campo, valor):
        if campo not in CAMPOS_PERFIL:
            raise ValueError(f"Campo no válido: {campo}")
        with self._lock:
            self.con.execute(f"UPDATE usuarios SET {campo} = ? WHERE id = ?", (valor, usuario_id))
            self.con.commit()

    def listar_usuarios(self):
        with self._lock:
            return self.con.execute("SELECT * FROM usuarios ORDER BY id").fetchall()

    def obtener_usuario(self, usuario_id):
        with self._lock:
            return self.con.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()

    # ---------- recuerdos ----------
    def guardar_recuerdo(self, usuario_id, texto, categoria="dato", importancia=3, embedding=None):
        importancia = max(1, min(5, int(importancia)))
        with self._lock:
            cur = self.con.execute(
                "INSERT INTO recuerdos (usuario_id, texto, categoria, importancia, embedding, creado) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (usuario_id, texto, categoria, importancia, embedding, self._ahora()))
            self.con.commit()
            return cur.lastrowid

    def guardar_hecho(self, usuario_id, texto):  # nombre antiguo, por compatibilidad
        return self.guardar_recuerdo(usuario_id, texto)

    def listar_hechos(self, usuario_id):
        with self._lock:
            filas = self.con.execute(
                "SELECT texto FROM recuerdos WHERE usuario_id = ? ORDER BY id", (usuario_id,)).fetchall()
        return [f["texto"] for f in filas]

    def recuerdos_sin_embedding(self, usuario_id):
        with self._lock:
            filas = self.con.execute(
                "SELECT id, texto FROM recuerdos WHERE usuario_id = ? AND embedding IS NULL",
                (usuario_id,)).fetchall()
        return [(f["id"], f["texto"]) for f in filas]

    def recuerdos_con_embedding(self, usuario_id):
        with self._lock:
            filas = self.con.execute(
                "SELECT id, texto, importancia, embedding FROM recuerdos "
                "WHERE usuario_id = ? AND embedding IS NOT NULL", (usuario_id,)).fetchall()
        return [(f["id"], f["texto"], f["importancia"], f["embedding"]) for f in filas]

    def poner_embedding(self, recuerdo_id, blob):
        with self._lock:
            self.con.execute("UPDATE recuerdos SET embedding = ? WHERE id = ?", (blob, recuerdo_id))
            self.con.commit()

    def limpiar_embeddings(self, usuario_id):
        with self._lock:
            self.con.execute("UPDATE recuerdos SET embedding = NULL WHERE usuario_id = ?", (usuario_id,))
            self.con.commit()

    def borrar_recuerdo(self, recuerdo_id):
        with self._lock:
            self.con.execute("DELETE FROM recuerdos WHERE id = ?", (recuerdo_id,))
            self.con.commit()

    def marcar_uso(self, ids):
        with self._lock:
            for i in ids:
                self.con.execute(
                    "UPDATE recuerdos SET usos = usos + 1, ultimo_uso = ? WHERE id = ?",
                    (self._ahora(), i))
            self.con.commit()

    # ---------- historial y resumen ----------
    def guardar_mensaje(self, usuario_id, rol, texto):
        with self._lock:
            self.con.execute(
                "INSERT INTO mensajes (usuario_id, rol, texto, creado) VALUES (?, ?, ?, ?)",
                (usuario_id, rol, texto, self._ahora()))
            self.con.commit()

    def ultimos_mensajes(self, usuario_id, n=10):
        with self._lock:
            filas = self.con.execute(
                "SELECT rol, texto FROM mensajes WHERE usuario_id = ? ORDER BY id DESC LIMIT ?",
                (usuario_id, n)).fetchall()
        return [{"role": f["rol"], "content": f["texto"]} for f in reversed(filas)]

    def mensajes_despues(self, usuario_id, desde_id):
        with self._lock:
            filas = self.con.execute(
                "SELECT id, rol, texto FROM mensajes WHERE usuario_id = ? AND id > ? ORDER BY id",
                (usuario_id, desde_id)).fetchall()
        return [(f["id"], f["rol"], f["texto"]) for f in filas]

    def obtener_resumen(self, usuario_id):
        """Devuelve (texto, hasta_id). Vacío si aún no hay resumen."""
        with self._lock:
            f = self.con.execute(
                "SELECT texto, hasta_id FROM resumenes WHERE usuario_id = ?", (usuario_id,)).fetchone()
        return (f["texto"], f["hasta_id"]) if f else ("", 0)

    def guardar_resumen(self, usuario_id, texto, hasta_id):
        with self._lock:
            self.con.execute(
                "INSERT INTO resumenes (usuario_id, texto, hasta_id, actualizado) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(usuario_id) DO UPDATE SET texto = excluded.texto, "
                "hasta_id = excluded.hasta_id, actualizado = excluded.actualizado",
                (usuario_id, texto, hasta_id, self._ahora()))
            self.con.commit()

    # ---------- rutinas ----------
    def guardar_rutina(self, usuario_id, nombre, pasos):
        with self._lock:
            self.con.execute(
                "INSERT INTO rutinas (usuario_id, nombre, pasos, creado) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(usuario_id, nombre) DO UPDATE SET pasos = excluded.pasos",
                (usuario_id, nombre, json.dumps(pasos, ensure_ascii=False), self._ahora()))
            self.con.commit()

    def listar_rutinas(self, usuario_id):
        with self._lock:
            filas = self.con.execute(
                "SELECT nombre, pasos FROM rutinas WHERE usuario_id = ? ORDER BY id", (usuario_id,)).fetchall()
        return [(f["nombre"], json.loads(f["pasos"])) for f in filas]

    def borrar_rutina(self, usuario_id, nombre):
        with self._lock:
            cur = self.con.execute(
                "DELETE FROM rutinas WHERE usuario_id = ? AND nombre = ?", (usuario_id, nombre))
            self.con.commit()
            return cur.rowcount > 0

    # ---------- prompt personalizado ----------
    def construir_prompt(self, usuario_id, recuerdos=None, resumen=""):
        u = self.obtener_usuario(usuario_id)
        partes = [
            "Tú eres Xiro, el asistente personal. La persona con la que hablas se llama "
            f"{u['nombre']} (ese es su nombre, no el tuyo).",
            "Esto es lo que el usuario te contó de sí mismo:",
        ]
        if u["profesion"]:
            partes.append(f"- A qué se dedica (en sus palabras): {u['profesion']}")
        if u["instrucciones"]:
            partes.append(f"- Cómo quiere que lo ayudes (en sus palabras): {u['instrucciones']}")
        if u["tono"]:
            partes.append(f"- Trátalo con un tono {u['tono']}.")
        if resumen:
            partes.append("Resumen de charlas anteriores:\n" + resumen)
        if recuerdos:
            partes.append("Recuerdos relevantes (los guardaste tú o te pidió guardarlos; algunos "
                          "están escritos en primera persona por él):\n- " + "\n- ".join(recuerdos))
        return "\n".join(partes)
