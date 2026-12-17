"""Intelligence: qué modelo usar según el hardware de cada persona."""
import shutil
import subprocess

# (VRAM mínima en GB, modelo). Se elige el primero que tu GPU aguante.
CATALOGO = [
    (14.0, "qwen3:14b"),
    (7.0, "qwen3:8b"),
    (3.5, "qwen3:4b"),
    (0.0, "qwen3:1.7b"),
]


def vram_gb():
    """VRAM de la GPU NVIDIA en GB (0 si no hay)."""
    if not shutil.which("nvidia-smi"):
        return 0.0
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        valores = [float(x) for x in r.stdout.split() if x.replace(".", "", 1).isdigit()]
        return max(valores) / 1024 if valores else 0.0
    except Exception:
        return 0.0


def elegir_modelo(forzado=None):
    if forzado:
        return forzado
    vram = vram_gb()
    for minimo, modelo in CATALOGO:
        if vram >= minimo:
            return modelo
    return CATALOGO[-1][1]
