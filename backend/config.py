"""Pastas e configurações do Sistema de Cortes.

Tudo fica dentro da pasta do projeto, para rodar igual no Windows, macOS e
Linux, direto pelo Claude Code, sem precisar de administrador:

    input/   o vídeo bruto (video.mp4), cenas de apoio em input/broll, trilhas em input/music
    data/    arquivos de trabalho de cada projeto (timeline.json, events.jsonl, áudio, quadros)
    output/  os vídeos verticais prontos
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
    """Lê as linhas CHAVE=valor do .env para o os.environ (nunca sobrescreve o que já existe).

    Um leitor pequeno de propósito: uma dependência a menos para instalar no PC do dono.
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
