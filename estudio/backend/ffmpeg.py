"""FFmpeg helpers: find the binary, read media facts, run with live progress.

The user's PC may have no FFmpeg installed and no admin rights to install
one, so the fallback is the static binary shipped by the ``imageio-ffmpeg``
pip package. That build has no ffprobe, so media facts are read from the
``ffmpeg -i`` banner instead.
"""
import os
import re
import shutil
import subprocess
import threading
from functools import lru_cache

from . import config


class FFmpegError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def binario():
    escolhido = config.env("FFMPEG_BIN")
    if escolhido and os.path.exists(escolhido):
        return escolhido
    no_path = shutil.which("ffmpeg")
    if no_path:
        return no_path
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:  # noqa: BLE001 - explained to the user below
        raise FFmpegError("FFmpeg não encontrado. Rode o iniciar (ele instala o imageio-ffmpeg) "
                          "ou instale o FFmpeg e coloque no PATH.") from e


def _sem_janela():
    """On Windows, keep FFmpeg from flashing a console window."""
    if os.name == "nt":
        return {"creationflags": 0x08000000}
    return {}


def rodar(args, timeout=None):
    """Run ffmpeg with ``args``; raise FFmpegError with the last stderr lines on failure."""
    cmd = [binario(), "-hide_banner", "-y", *[str(a) for a in args]]
    r = subprocess.run(cmd, capture_output=True, timeout=timeout, **_sem_janela())
    if r.returncode != 0:
        cauda = r.stderr.decode("utf-8", "replace").strip().splitlines()[-12:]
        raise FFmpegError("FFmpeg falhou:\n" + "\n".join(cauda))
    return r


def rodar_com_progresso(args, ao_progresso=None, ao_log=None, cancelar=None):
    """Run ffmpeg reporting ``frame`` / ``out_time`` as it encodes.

    ``ao_progresso(dict)`` receives frame, segundos and speed; ``cancelar()``
    returning True stops the encode. Returns the stderr tail.
    """
    cmd = [binario(), "-hide_banner", "-y", "-nostats", "-progress", "pipe:1", *[str(a) for a in args]]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **_sem_janela())
    cauda = []

    def ler_erros():
        for linha in iter(p.stderr.readline, b""):
            texto = linha.decode("utf-8", "replace").rstrip()
            if texto:
                cauda.append(texto)
                del cauda[:-40]
                if ao_log:
                    ao_log(texto)

    t = threading.Thread(target=ler_erros, daemon=True)
    t.start()
    bloco = {}
    for linha in iter(p.stdout.readline, b""):
        if cancelar and cancelar():
            p.kill()
            break
        chave, _, valor = linha.decode("utf-8", "replace").strip().partition("=")
        bloco[chave] = valor
        if chave == "progress":
            if ao_progresso:
                ms = bloco.get("out_time_us") or bloco.get("out_time_ms") or "0"
                try:
                    seg = max(0.0, int(ms) / 1e6)
                except ValueError:
                    seg = 0.0
                ao_progresso({"frame": int(bloco.get("frame", "0") or 0), "segundos": seg,
                              "speed": bloco.get("speed", "").replace("x", "").strip()})
            bloco = {}
    p.wait()
    t.join(timeout=5)
    if cancelar and cancelar():
        raise FFmpegError("Render cancelado.")
    if p.returncode != 0:
        raise FFmpegError("FFmpeg falhou:\n" + "\n".join(cauda[-12:]))
    return "\n".join(cauda[-12:])


_RE_DUR = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_RE_VIDEO = re.compile(r"Stream #\S+.*?Video:.*?(\d{2,5})x(\d{2,5})")
_RE_FPS = re.compile(r"(\d+(?:\.\d+)?)\s*fps")
_RE_ROT = re.compile(r"rotation of (-?\d+(?:\.\d+)?) degrees|rotate\s*:\s*(-?\d+)")


def info(caminho):
    """Duration, size, fps and whether there is audio, from the ``ffmpeg -i`` banner."""
    cmd = [binario(), "-hide_banner", "-i", str(caminho)]
    r = subprocess.run(cmd, capture_output=True, **_sem_janela())
    txt = r.stderr.decode("utf-8", "replace")
    m = _RE_DUR.search(txt)
    if not m:
        raise FFmpegError(f"Não consegui ler o arquivo {os.path.basename(str(caminho))}.")
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    largura = altura = 0
    fps = 30.0
    tem_video = False
    for linha in txt.splitlines():
        if "Video:" in linha and "Stream #" in linha and not tem_video:
            mv = _RE_VIDEO.search(linha)
            if mv and "attached pic" not in linha:
                largura, altura = int(mv.group(1)), int(mv.group(2))
                tem_video = True
                mf = _RE_FPS.search(linha)
                if mf:
                    fps = float(mf.group(1))
    rot = _RE_ROT.search(txt)
    if rot:
        graus = abs(float(rot.group(1) or rot.group(2) or 0)) % 180
        if graus == 90:
            largura, altura = altura, largura
    return {
        "duracao": round(dur, 3),
        "largura": largura,
        "altura": altura,
        "fps": round(fps, 3) if fps else 30.0,
        "tem_video": tem_video,
        "tem_audio": "Audio:" in txt,
    }


def extrair_quadro(video, segundo, destino, largura=320):
    """One JPEG thumbnail at ``segundo``."""
    rodar(["-ss", f"{max(0.0, segundo):.2f}", "-i", video, "-frames:v", "1",
           "-vf", f"scale={largura}:-2", "-q:v", "4", destino])
    return destino
