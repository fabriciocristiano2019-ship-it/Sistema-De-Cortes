"""Entrega dos vídeos prontos: uma pasta para cada corte, com tudo para postar.

    output/
      deu-tudo-errado-gta-6-parte-4_20261130-1655/       <- um vídeo longo (uma rodada de cortes)
        Corte 01 - GTA 6 GAMEPLAY ESSE FINAL FOI CRUEL/
          GTA 6 GAMEPLAY ESSE FINAL FOI CRUEL.mp4    o vídeo, com a legenda já gravada na imagem
          GTA 6 GAMEPLAY ESSE FINAL FOI CRUEL.txt    título, descrição e hashtags para copiar
        Corte 02 - .../

Só esses dois arquivos (pedido do dono). Um vídeo editado inteiro (sem cortes) ganha uma pasta
só dele, com os mesmos dois arquivos.
"""
import re
from datetime import datetime

from . import config, timeline

PROIBIDOS = r'[<>:"/\\|?*\x00-\x1f]'        # o Windows não aceita esses no nome da pasta


def nome_de_pasta(texto, limite=70):
    """O título vira um nome de pasta que o Windows aceita (sem emoji nem sinais proibidos)."""
    t = re.sub(r"#\w+", " ", str(texto or ""))              # hashtag do título não entra no nome do arquivo
    t = re.sub(PROIBIDOS, " ", t)
    t = "".join(c for c in t if c.isalnum() or c in " -_'!.,()&+")
    t = re.sub(r"\s+", " ", t).strip(" .")
    if len(t) > limite:
        t = t[:limite].rsplit(" ", 1)[0]
    return t.strip(" .") or "video"


def pasta_da_rodada(projeto):
    """Pasta do vídeo longo (todos os cortes de uma rodada ficam juntos)."""
    return f"{timeline.slug(projeto.get('nome') or 'video')}_{datetime.now():%Y%m%d-%H%M}"


def _livre(pasta):
    if not pasta.exists():
        return pasta
    k = 2
    while (pasta.parent / f"{pasta.name} ({k})").exists():
        k += 1
    return pasta.parent / f"{pasta.name} ({k})"


def preparar(projeto, post):
    """(pasta, nome do vídeo) onde o render grava. Cria a pasta."""
    n = projeto.get("n_corte")
    titulo = nome_de_pasta(post.get("titulo"))
    if n:
        base = config.OUTPUT / (projeto.get("pasta_saida") or pasta_da_rodada(projeto))
        pasta = _livre(base / f"Corte {int(n):02d} - {titulo}")
    else:
        pasta = _livre(config.OUTPUT / pasta_da_rodada(projeto))
    nome = f"{titulo}.mp4"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta, nome
