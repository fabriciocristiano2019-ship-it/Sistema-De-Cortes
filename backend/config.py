"""Paths and settings of the Sistema de Cortes.

Everything lives inside the project folder so it runs the same on Windows,
macOS and Linux, straight from Claude Code, with no admin rights:

    input/   the raw video (video.mp4), B-roll in input/broll, music in input/music
    data/    per-project working files (timeline.json, events.jsonl, audio, frames)
    output/  the finished vertical videos
"""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
WEB = RAIZ / "web"
INPUT = RAIZ / "input"
OUTPUT = RAIZ / "output"
DATA = RAIZ / "data"
FONTES = WEB / "fonts"
PROJETO_PADRAO = RAIZ / "project.json"

LARGURA, ALTURA, FPS = 1080, 1920, 30
PORTA = 3010

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi"}
IMAGEM_EXT = {".jpg", ".jpeg", ".png", ".webp"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}


def carregar_env(caminho=None):
    """Read KEY=value lines from .env into os.environ (never overrides what is set).

    A tiny parser on purpose: one less dependency to install on the user's PC.
    """
    caminho = Path(caminho or RAIZ / ".env")
    if not caminho.exists():
        return {}
    lidos = {}
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        chave, valor = chave.strip(), valor.strip().strip('"').strip("'")
        if chave and chave not in os.environ:
            os.environ[chave] = valor
            lidos[chave] = valor
    return lidos


def env(nome, padrao=""):
    return os.environ.get(nome, padrao).strip()


def garantir_pastas():
    for p in (INPUT, INPUT / "broll", INPUT / "music", OUTPUT, DATA):
        p.mkdir(parents=True, exist_ok=True)
