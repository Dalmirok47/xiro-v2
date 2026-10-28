import os
import sqlite3
from datetime import datetime
from pathlib import Path


CAMPOS_PERFIL = ("nombre", "profesion", "tono", "instrucciones")


def carpeta_datos() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    ruta = Path(base) / "Xiro"
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


class Memoria:
    def __init__(self, ruta_db=None):
        self.ruta = Path(ruta_db) if ruta_db else carpeta_datos() / "xiro.db"
        self.con = sqlite3.connect(self.ruta, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(
            """
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT UNIQUE NOT NULL,
                profesion TEXT DEFAULT '',
                tono TEXT DEFAULT '',
                instrucciones TEXT DEFAULT '',
                creado TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS hechos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario_id INTEGER NOT NULL,
                texto TEXT NOT NULL,
                creado TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS mensajes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                usuario_id INTEGER NOT NULL,
                rol TEXT NOT NULL,
                texto TEXT NOT NULL,
                creado TEXT NOT NULL
            );
            """
        )
        self.con.commit()

    @staticmethod
    def _ahora():
        return datetime.now().isoformat(timespec="seconds")

    # ---- usuarios ----
    def crear_usuario(self, nombre, profesion="", tono="", instrucciones=""):
        cur = self.con.execute(
            "INSERT INTO usuarios (nombre, profesion, tono, instrucciones, creado) "
            "VALUES (?, ?, ?, ?, ?)",
            (nombre, profesion, tono, instrucciones, self._ahora()),
        )
        self.con.commit()
        return cur.lastrowid

    def actualizar_usuario(self, usuario_id, campo, valor):
        if campo not in CAMPOS_PERFIL:
            raise ValueError(f"Campo no válido: {campo}")
        self.con.execute(f"UPDATE usuarios SET {campo} = ? WHERE id = ?", (valor, usuario_id))
        self.con.commit()

    def listar_usuarios(self):
        return self.con.execute("SELECT * FROM usuarios ORDER BY id").fetchall()

    def obtener_usuario(self, usuario_id):
        return self.con.execute(
            "SELECT * FROM usuarios WHERE id = ?", (usuario_id,)
        ).fetchone()

    # ---- recuerdos ----
    def guardar_hecho(self, usuario_id, texto):
        self.con.execute(
            "INSERT INTO hechos (usuario_id, texto, creado) VALUES (?, ?, ?)",
            (usuario_id, texto, self._ahora()),
        )
        self.con.commit()

    def listar_hechos(self, usuario_id):
        filas = self.con.execute(
            "SELECT texto FROM hechos WHERE usuario_id = ? ORDER BY id", (usuario_id,)
        ).fetchall()
        return [f["texto"] for f in filas]

    # ---- historial ----
    def guardar_mensaje(self, usuario_id, rol, texto):
        self.con.execute(
            "INSERT INTO mensajes (usuario_id, rol, texto, creado) VALUES (?, ?, ?, ?)",
            (usuario_id, rol, texto, self._ahora()),
        )
        self.con.commit()

    def ultimos_mensajes(self, usuario_id, n=10):
        filas = self.con.execute(
            "SELECT rol, texto FROM mensajes WHERE usuario_id = ? "
            "ORDER BY id DESC LIMIT ?",
            (usuario_id, n),
        ).fetchall()
        return [{"role": f["rol"], "content": f["texto"]} for f in reversed(filas)]

    # ---- prompt personalizado ----
    def construir_prompt(self, usuario_id):
        u = self.obtener_usuario(usuario_id)
        partes = [f"Eres Xiro, el asistente de voz personal de {u['nombre']}."]
        if u["profesion"]:
            partes.append(f"Se dedica a: {u['profesion']}.")
        if u["tono"]:
            partes.append(f"Háblale con un tono {u['tono']}.")
        if u["instrucciones"]:
            partes.append(f"Instrucciones del usuario: {u['instrucciones']}")
        hechos = self.listar_hechos(usuario_id)
        if hechos:
            partes.append("Cosas que debes recordar:\n- " + "\n- ".join(hechos))
        return "\n".join(partes)