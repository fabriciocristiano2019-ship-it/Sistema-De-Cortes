"""Efeitos sonoros e trilhas para a VERONICA.

Três fontes grátis, da melhor para a reserva (dono, 29-nov-2026, a partir do
vídeo "conserte o som do Claude"):

1. earshot (MIT, github.com/Leonxlnx/earshot): cria um efeito com som real a
   partir de um pedido em palavras, no processador, sem internet. Instalação
   opcional (requirements-audio.txt). A skill fica em .claude/skills/earshot.
2. Openverse (api.openverse.org): milhões de gravações com licença aberta;
   usado para a trilha quando o project.json pede. Os créditos vão para um
   .txt ao lado do vídeo, porque a licença CC BY exige atribuição.
3. Síntese com numpy (sintese.py): sempre disponível, a reserva.

Onde cada efeito cai segue a regra do sfx-sync (skill em .claude/skills/sfx-sync):
no quadro em que o olho vê a mudança, com o pico do whoosh no corte.
"""
import json
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from . import config, sintese

# efeito -> pedido ao earshot (em inglês: é a língua que o earshot entende)
PEDIDOS = {
    "whoosh": "a fast cinematic whoosh transition",
    "pop": "a soft pop appearing",
    "impacto": "a deep cinematic impact hit",
    "riser": "a riser before a reveal, 1.2 seconds",
}


def _earshot_bin():
    perto = Path(sys.executable).parent / ("earshot.exe" if sys.platform == "win32" else "earshot")
    return str(perto) if perto.exists() else shutil.which("earshot")


def tem_earshot():
    return _earshot_bin() is not None


def gerar(nome, destino):
    """Grava o efeito ``nome`` em ``destino`` (wav). Devolve a fonte usada."""
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    exe = _earshot_bin()
    if exe and nome in PEDIDOS:
        try:
            r = subprocess.run([exe, "make", PEDIDOS[nome], "-o", str(destino)], capture_output=True, timeout=120)
            if r.returncode == 0 and destino.exists():
                return "earshot"
        except (OSError, subprocess.TimeoutExpired):
            pass                       # earshot quebrado ou lento: usa a síntese local
    sinal = {"whoosh": sintese.whoosh, "pop": sintese.pop,
             "impacto": lambda: sintese.whoosh(0.3, seed=9) * 0.6 + _grave(),
             "riser": lambda: sintese.whoosh(1.2, seed=5)}[nome]()
    sintese.salvar_wav(destino, sinal)
    return "síntese local"


def _grave():
    import numpy as np
    n = int(0.3 * sintese.SR)
    t = np.arange(n) / sintese.SR
    return (np.sin(2 * np.pi * (45 + 60 * np.exp(-t * 25)) * t) * np.exp(-t * 9) * 0.9).astype("float32")


# --------------------------------------------------------------------------- #
# Openverse
# --------------------------------------------------------------------------- #
API = "https://api.openverse.org/v1/audio/"


def buscar_openverse(termos, categoria="music", licencas="cc0,by", quantos=5, timeout=20):
    """Busca áudios com licença aberta. Devolve [{titulo, autor, licenca, url, pagina, duracao, formato, credito}]."""
    q = urllib.parse.urlencode({"q": termos, "license": licencas, "category": categoria,
                                "page_size": quantos, "mature": "false"})
    req = urllib.request.Request(f"{API}?{q}", headers={"User-Agent": "SistemaDeCortes/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # nosec B310 - endereço fixo https da API
        dados = json.loads(r.read().decode("utf-8"))
    out = []
    for item in dados.get("results", []):
        if not item.get("url") or urllib.parse.urlparse(str(item["url"])).scheme != "https":
            continue
        licenca = f"CC {str(item.get('license', '')).upper()} {item.get('license_version', '')}".strip()
        out.append({
            "titulo": item.get("title") or "sem título",
            "autor": item.get("creator") or "autor desconhecido",
            "licenca": licenca,
            "licenca_url": item.get("license_url"),
            "url": item["url"],
            "pagina": item.get("foreign_landing_url"),
            "duracao": (item.get("duration") or 0) / 1000.0,
            "formato": item.get("filetype") or Path(urllib.parse.urlparse(item["url"]).path).suffix.lstrip("."),
            "credito": item.get("attribution") or f"\"{item.get('title')}\" por {item.get('creator')} ({licenca})",
        })
    return out


def _so_https(url):
    """Só downloads da web de verdade: um endereço file:// ou ftp:// numa resposta de API nunca é aberto."""
    if urllib.parse.urlparse(str(url)).scheme != "https":
        raise ValueError(f"Endereço recusado (só https): {str(url)[:80]}")
    return url


def baixar(url, destino, timeout=60, limite_mb=40):
    req = urllib.request.Request(_so_https(url), headers={"User-Agent": "SistemaDeCortes/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(destino, "wb") as f:  # nosec B310 - só https (_so_https)
        total = 0
        while True:
            bloco = r.read(1 << 16)
            if not bloco:
                break
            total += len(bloco)
            if total > limite_mb * 1024 * 1024:
                raise ValueError("Arquivo de áudio grande demais.")
            f.write(bloco)
    return destino


def trilha_openverse(termos, pasta, duracao_min=20):
    """Baixa a primeira trilha que serve; devolve (caminho, info) ou (None, None)."""
    for item in buscar_openverse(termos):
        if item["duracao"] and item["duracao"] < duracao_min:
            continue
        ext = (item["formato"] or "mp3").lower()
        if ext not in ("mp3", "wav", "ogg", "flac", "m4a"):
            continue
        destino = Path(pasta) / f"openverse_trilha.{ext}"
        baixar(item["url"], destino)
        return destino, item
    return None, None


def config_trilha(projeto):
    """'auto' (input/music, senão composta), 'gerada' ou 'openverse:<palavras da busca>'."""
    return str((projeto.get("audio") or {}).get("trilha") or config.env("TRILHA", "auto"))
