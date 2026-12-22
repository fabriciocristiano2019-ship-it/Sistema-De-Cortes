"""Escolhe quem codifica o vídeo final: a placa de vídeo, se houver uma que passe no teste, ou o processador.

Placa NVIDIA (nvenc), Intel (qsv) ou AMD (amf) codifica muito mais rápido e deixa o processador livre
para os filtros. Só que "o FFmpeg conhece a placa" não quer dizer que ela funciona: driver velho ou placa
sem suporte dá erro, ou pior, imagem estragada. Por isso cada uma passa por um teste de 1 segundo que
confere a imagem. O resultado fica em data/_codificador.json por 30 dias. Falhou no teste ou no meio do
render: volta sozinho para o processador (x264), que sempre funciona.

No .env, CODIFICADOR=cpu desliga a placa; CODIFICADOR=nvenc, qsv ou amf força uma delas (se passar no teste).
"""
import re
import tempfile
import time
from pathlib import Path

from . import config, ffmpeg, timeline

# qualidade -> opções do FFmpeg de cada codificador
CPU = {"rapida": ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22"],
       "alta": ["-c:v", "libx264", "-preset", "fast", "-crf", "18"]}
PLACAS = {
    "nvenc": {"nome": "NVIDIA", "formato": "yuv420p", "extra": ["-profile:v", "high", "-bf", "2"],
              "rapida": ["-c:v", "h264_nvenc", "-preset", "p3", "-rc", "vbr", "-cq", "25", "-b:v", "0"],
              "alta": ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "20", "-b:v", "0", "-spatial-aq", "1"]},
    "qsv": {"nome": "Intel", "formato": "nv12", "extra": ["-profile:v", "high"],
            "rapida": ["-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", "25"],
            "alta": ["-c:v", "h264_qsv", "-preset", "medium", "-global_quality", "20"]},
    "amf": {"nome": "AMD", "formato": "yuv420p", "extra": ["-profile:v", "high"],
            "rapida": ["-c:v", "h264_amf", "-quality", "speed", "-rc", "cqp", "-qp_i", "24", "-qp_p", "26"],
            "alta": ["-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp", "-qp_i", "19", "-qp_p", "21"]},
}
VALIDADE = 30 * 24 * 3600
PSNR_MINIMO = 32.0          # abaixo disto a imagem do teste saiu estragada


def opcoes(placa, qualidade):
    """Opções de vídeo do FFmpeg para a placa (ou None = processador)."""
    qualidade = qualidade if qualidade in CPU else "alta"
    if not placa:
        return [*CPU[qualidade], "-pix_fmt", "yuv420p"]
    p = PLACAS[placa]
    return [*p[qualidade], *p["extra"], "-pix_fmt", p["formato"]]


def testar(placa):
    """True se a placa codifica 1 segundo de 1080x1920 e a imagem volta igual."""
    fonte = f"testsrc2=s={config.LARGURA}x{config.ALTURA}:r={config.FPS}:d=1"
    try:
        with tempfile.TemporaryDirectory() as pasta:
            arq = Path(pasta) / "teste.mp4"
            ffmpeg.rodar(["-f", "lavfi", "-i", fonte, *opcoes(placa, "alta"), arq], timeout=40)
            r = ffmpeg.rodar(["-i", arq, "-f", "lavfi", "-i", fonte, "-lavfi", "[0:v][1:v]psnr", "-f", "null", "-"], timeout=40)
    except Exception:  # noqa: BLE001 - sem placa, driver velho, travou: vale o processador
        return False
    txt = r.stderr.decode("utf-8", "replace")
    media = re.search(r"average:([\d.]+|inf)", txt)
    quadros = re.findall(r"frame=\s*(\d+)", txt)
    return bool(media and float(media.group(1)) >= PSNR_MINIMO and quadros and int(quadros[-1]) == config.FPS)


def _arquivo():
    return config.DATA / "_codificador.json"


def escolher():
    """A placa a usar ("nvenc", "qsv", "amf") ou None. O teste roda uma vez e fica guardado."""
    pedido = config.env("CODIFICADOR", "auto").lower()
    if pedido == "cpu":
        return None
    guardado = timeline.ler_json(_arquivo(), {}) or {}
    chave = f"{ffmpeg.binario()}|{pedido}"
    if guardado.get("chave") == chave and time.time() - float(guardado.get("quando") or 0) < VALIDADE:
        placa = guardado.get("placa")
        return placa if placa in PLACAS else None
    candidatas = [pedido] if pedido in PLACAS else list(PLACAS)
    placa = next((p for p in candidatas if testar(p)), None)
    guardar(placa, chave)
    return placa


def guardar(placa, chave=None):
    timeline.salvar_json(_arquivo(), {"placa": placa, "quando": time.time(),
                                      "chave": chave or f"{ffmpeg.binario()}|{config.env('CODIFICADOR', 'auto').lower()}"})
