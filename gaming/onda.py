"""Forma de onda do vídeo bruto (owner, 28-nov-2026): the mesa de edição
draws the real audio of the gameplay under its timeline, like the reference
video. One pass of FFmpeg at a low sample rate, cached next to the job."""
import json
import os
import subprocess

import numpy as np

BARRAS = 800
TAXA = 2000          # Hz: plenty for a loudness outline, ~7 MB of samples for 30 min


def picos(amostras, barras=BARRAS):
    """Peak level of each slice, 0..1 (relative to the loudest slice)."""
    a = np.abs(np.asarray(amostras, dtype=np.float32))
    if a.size == 0:
        return []
    n = min(barras, a.size)
    fatias = np.array_split(a, n)
    p = np.array([f.max() for f in fatias], dtype=np.float32)
    topo = float(p.max()) or 1.0
    return [round(float(v) / topo, 3) for v in p]


def calcular(fonte, destino):
    """Waveform of ``fonte`` as {"barras": [...], "duracao": s}, cached at ``destino``."""
    if os.path.exists(destino) and os.path.getmtime(destino) >= os.path.getmtime(fonte):
        with open(destino, encoding="utf-8") as f:
            return json.load(f)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", fonte, "-vn", "-ac", "1",
                        "-ar", str(TAXA), "-f", "s16le", "-"], capture_output=True, timeout=900)
    amostras = np.frombuffer(r.stdout, dtype=np.int16) if r.returncode == 0 else np.array([], dtype=np.int16)
    dados = {"barras": picos(amostras), "duracao": round(amostras.size / TAXA, 2)}
    tmp = destino + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f)
    os.replace(tmp, destino)
    return dados
