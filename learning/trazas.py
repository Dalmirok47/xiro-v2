"""Learning: Xiro anota qué se pidió, cómo lo resolvió y si falló. Con esos datos
(solo en tu PC) puedes ver qué mejorar: `python -m learning.trazas`."""
import re
from datetime import datetime

from core.util import normalizar

_CORRECCION = re.compile(
    r"\b(te equivocaste|no entendiste|no era eso|no es eso|eso no era|eso no es lo que|"
    r"no es lo que|esta mal|estas mal|no hiciste|no hizo lo que)\b")


def es_correccion(texto):
    """¿El usuario está diciendo que Xiro se equivocó?"""
    return _CORRECCION.search(normalizar(texto)) is not None


class Trazas:
    def __init__(self, memoria):
        self.memoria = memoria
        with memoria._lock:
            memoria.con.execute(
                "CREATE TABLE IF NOT EXISTS trazas ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, usuario_id INTEGER NOT NULL, "
                "ts TEXT NOT NULL, entrada TEXT, ruta TEXT, herramientas TEXT, "
                "respuesta TEXT, ms INTEGER, resultado TEXT DEFAULT 'ok')")
            memoria.con.commit()

    def registrar(self, usuario_id, entrada, ruta, herramientas, respuesta, ms, resultado="ok"):
        with self.memoria._lock:
            self.memoria.con.execute(
                "INSERT INTO trazas (usuario_id, ts, entrada, ruta, herramientas, respuesta, ms, resultado) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (usuario_id, datetime.now().isoformat(timespec="seconds"), entrada, ruta,
                 herramientas, respuesta, int(ms), resultado))
            self.memoria.con.commit()

    def marcar_ultima(self, usuario_id, resultado):
        with self.memoria._lock:
            self.memoria.con.execute(
                "UPDATE trazas SET resultado = ? WHERE id = "
                "(SELECT MAX(id) FROM trazas WHERE usuario_id = ?)", (resultado, usuario_id))
            self.memoria.con.commit()

    def ultimas(self, usuario_id, n=30, solo_fallos=False):
        sql = "SELECT * FROM trazas WHERE usuario_id = ?"
        if solo_fallos:
            sql += " AND resultado != 'ok'"
        with self.memoria._lock:
            return self.memoria.con.execute(sql + " ORDER BY id DESC LIMIT ?", (usuario_id, n)).fetchall()

    def resumen(self, usuario_id):
        with self.memoria._lock:
            filas = self.memoria.con.execute(
                "SELECT ruta, COUNT(*) AS n, CAST(AVG(ms) AS INTEGER) AS ms, "
                "SUM(resultado != 'ok') AS fallos FROM trazas WHERE usuario_id = ? GROUP BY ruta",
                (usuario_id,)).fetchall()
        return [dict(f) for f in filas]


if __name__ == "__main__":  # python -m learning.trazas
    from memory.store import Memoria
    memoria = Memoria()
    usuarios = memoria.listar_usuarios()
    if not usuarios:
        print("Aún no hay usuarios.")
    else:
        trazas = Trazas(memoria)
        uid = usuarios[0]["id"]
        print("== Por tipo de respuesta ==")
        for r in trazas.resumen(uid):
            print(f"{r['ruta']:10} {r['n']:4} órdenes | {r['ms']} ms promedio | {r['fallos']} fallos")
        print("\n== Últimos fallos ==")
        for t in trazas.ultimas(uid, 15, solo_fallos=True):
            print(f"[{t['ts']}] {t['entrada']!r} -> {t['respuesta']!r}  ({t['ruta']}, {t['herramientas']})")
