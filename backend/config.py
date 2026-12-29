"""Pastas e configurações do Sistema de Cortes.

Tudo fica dentro da pasta do projeto, para rodar igual no Windows, macOS e
Linux, direto pelo Claude Code, sem precisar de administrador:

    input/   o vídeo bruto (video.mp4), cenas de apoio em input/broll, trilhas em input/music
    data/    arquivos de trabalho de cada projeto (timeline.json, events.jsonl, áudio, quadros)
    output/  os vídeos verticais prontos
"""
import os
import re
import time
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


def ler_texto(caminho):
    """O texto de um arquivo que o dono pode ter salvo pelo Bloco de Notas: UTF-8 (com ou sem marca), Unicode ou ANSI."""
    dados = Path(caminho).read_bytes()
    if dados[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return dados.decode("utf-16", "replace")
    try:
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError:
        return dados.decode("cp1252", "replace")


def trocar(novo, caminho):
    """``os.replace`` que insiste um pouco: no Windows a troca falha enquanto o antivírus ou outra leitura segura o arquivo."""
    for tentativa in range(20):
        try:
            return os.replace(novo, caminho)
        except PermissionError:
            if tentativa == 19:
                raise
            time.sleep(0.05)


def carregar_env(caminho=None):
    """Lê as linhas CHAVE=valor do .env para o os.environ (nunca sobrescreve o que já existe).

    Um leitor pequeno de propósito: uma dependência a menos para instalar no PC do dono.
    """
    caminho = Path(caminho or RAIZ / ".env")
    if not caminho.exists():
        return {}
    lidos = {}
    for linha in ler_texto(caminho).splitlines():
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


def gravar_env(nome, valor, caminho=None):
    """Grava ou apaga (valor vazio) uma linha do .env sem mexer nas outras. Só o dono do computador consegue ler o arquivo."""
    valor = str(valor or "").strip()
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", nome) or not re.fullmatch(r"[\x21-\x7e]*", valor):
        raise ValueError("Valor que não cabe no .env.")
    caminho = Path(caminho or RAIZ / ".env")
    # em bytes: as outras linhas ficam como estão, mesmo salvas pelo Bloco de Notas em outra codificação
    linhas = caminho.read_bytes().splitlines(keepends=True) if caminho.exists() else []
    linhas = [li for li in linhas if li.split(b"=", 1)[0].strip() != nome.encode()]
    if valor:
        if linhas and not linhas[-1].endswith(b"\n"):
            linhas[-1] += b"\n"
        linhas.append(f"{nome}={valor}\n".encode())
        os.environ[nome] = valor
    else:
        os.environ.pop(nome, None)
    novo = caminho.with_name(caminho.name + ".novo")
    descritor = os.open(novo, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descritor, "wb") as f:
        f.write(b"".join(linhas))
    trocar(novo, caminho)


def garantir_pastas():
    for p in (INPUT, INPUT / "broll", INPUT / "music", OUTPUT, DATA):
        p.mkdir(parents=True, exist_ok=True)
