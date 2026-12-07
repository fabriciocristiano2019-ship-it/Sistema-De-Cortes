"""Entrega dos vídeos prontos: uma pasta para cada corte, com tudo para postar.

    output/
      deu-tudo-errado-gta-6-parte-4_20261130-1655/       <- um vídeo longo (uma rodada de cortes)
        Corte 01/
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
    return f"{timeline.slug(projeto.get('nome') or 'video')[:28].strip('-')}_{datetime.now():%Y%m%d-%H%M}"


def _livre(pasta):
    if not pasta.exists():
        return pasta
    k = 2
    while (pasta.parent / f"{pasta.name} ({k})").exists():
        k += 1
    return pasta.parent / f"{pasta.name} ({k})"


# O Windows recusa caminho com mais de 260 caracteres ("No such file or directory"). Com a pasta do
# programa dentro de Downloads e títulos compridos, o caminho do vídeo passava disso e o render falhava
# no fim. Fica uma folga: o caminho inteiro do vídeo não passa de 240 caracteres. A pasta de cada
# corte é só "Corte 03" para sobrar espaço para o título, que vai no nome dos dois arquivos.
CAMINHO_MAX = 240
TITULO_PASTA_MAX = 60


def _encurtar(t, n):
    t = t.strip()
    if len(t) <= n:
        return t
    return (t[:n].rsplit(" ", 1)[0] if " " in t[:n] else t[:n]).strip(" .-") or t[:n]


def preparar(projeto, post):
    """(pasta, nome do vídeo) onde o render grava. Cria a pasta. O caminho nunca passa de CAMINHO_MAX."""
    n = projeto.get("n_corte")
    titulo = _encurtar(nome_de_pasta(post.get("titulo")), TITULO_PASTA_MAX)

    def montar(tit):
        if n:
            base = config.OUTPUT / (projeto.get("pasta_saida") or pasta_da_rodada(projeto))
            return base / f"Corte {int(n):02d}", f"{tit}.mp4"
        return config.OUTPUT / pasta_da_rodada(projeto), f"{tit}.mp4"

    pasta, nome = montar(titulo)
    # (+5 de folga para o " (2)" de nome repetido)
    while len(str((pasta / nome).resolve())) + 5 > CAMINHO_MAX and len(titulo) > 12:
        titulo = _encurtar(titulo, len(titulo) - 6)
        pasta, nome = montar(titulo)
    if len(str((pasta / nome).resolve())) + 5 > CAMINHO_MAX:     # a pasta do programa já é funda demais
        nome = f"corte-{int(n):02d}.mp4" if n else "video.mp4"
    pasta = _livre(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta, nome
