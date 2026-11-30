"""Texto para postar: título, descrição e hashtags de cada vídeo pronto.

Quando o render termina, o sistema escreve o texto com base no que é falado no vídeo, pronto
para copiar e colar no Instagram (Reels) e no YouTube (Shorts). Com um modelo de linguagem no
.env, ele escreve o título; sem modelo, monta pelo gancho e pelas palavras-chave da fala.
O texto fica num .txt ao lado do vídeo, em output/, e aparece na tela com botão de copiar.
"""
import json
import re

from . import llm, texto

TITULO_MAX = 70            # cabe inteiro na tela do Shorts e do Reels
HASHTAGS_FIXAS = ["#shorts", "#reels"]


def _fala(tl):
    """O texto falado que ficou no vídeo final (sem as partes cortadas)."""
    cortes = tl.get("cortes") or []
    ps = [w["p"] for w in tl["transcricao"]["palavras"]
          if not cortes or any(a - 0.05 <= w["i"] <= b + 0.05 for a, b in cortes)]
    return " ".join(ps).strip()


def _curto(t, limite=TITULO_MAX):
    t = re.sub(r"\s+", " ", str(t)).strip().strip('"“”')
    if len(t) <= limite:
        return t
    corte = t[:limite].rsplit(" ", 1)[0].rstrip(",;:-–")
    return corte + "…"


def _hashtag(p):
    p = texto.normalizar(texto.limpar_palavra(p))
    p = re.sub(r"[^a-z0-9]", "", p)
    return f"#{p}" if len(p) >= 3 else ""


def _hashtags(lista):
    vistos, out = set(), []
    for h in list(lista) + HASHTAGS_FIXAS:
        h = h if str(h).startswith("#") else _hashtag(h)
        h = "#" + re.sub(r"[^\w]", "", h[1:].lower()) if h else ""
        if len(h) > 3 and h not in vistos:
            vistos.add(h)
            out.append(h)
    return out[:7]


def _heuristica(tl, fala):
    roteiro = tl.get("roteiro") or {}
    linhas = [x for x in (roteiro.get("titulo") or []) if x]
    base = " ".join(linhas) or roteiro.get("gancho") or fala.split(".")[0] or tl["projeto"]["nome"]
    titulo = _curto(base.rstrip("…").rstrip("."))
    titulo = titulo[:1].upper() + titulo[1:]
    chaves = texto.palavras_chave([fala], 4) if fala else []
    frases = [f.strip() for f in re.split(r"(?<=[.!?])\s+", fala) if f.strip()]
    descricao = _curto(" ".join(frases[:2]), 220) if frases else titulo
    return {"titulo": titulo, "descricao": descricao, "hashtags": _hashtags(chaves)}


def _com_llm(fala):
    sistema = ("Você é social media de vídeos curtos (Reels e Shorts) em português do Brasil. "
               "Escreve títulos que dão vontade de assistir, fiéis ao que é falado, sem mentira. Responda só com JSON.")
    pedido = (f"Escreva o texto para postar este vídeo curto. titulo: até {TITULO_MAX} caracteres, forte, sem "
              "hashtag e sem emoji demais. descricao: 1 ou 2 frases curtas que resumem o vídeo e chamam para "
              "comentar ou seguir. hashtags: 4 ou 5, em minúsculas, sem acento, ligadas ao assunto.\n"
              'Formato: {"titulo": "...", "descricao": "...", "hashtags": ["#...", "#..."]}\n\nFala do vídeo:\n'
              + json.dumps(fala[:4000], ensure_ascii=False))
    r = llm.pedir_json(sistema, pedido)
    if not str(r.get("titulo") or "").strip():
        raise llm.LLMIndisponivel("o modelo não escreveu título")
    return {"titulo": _curto(r["titulo"]), "descricao": _curto(r.get("descricao") or "", 300),
            "hashtags": _hashtags(r.get("hashtags") or [])}


def gerar(tl):
    """{titulo, descricao, hashtags, texto, origem} do vídeo. Nunca falha: sem modelo, usa a heurística."""
    fala = _fala(tl)
    origem = "heurística local"
    try:
        if not fala:
            raise llm.LLMIndisponivel("sem fala transcrita")
        post = _com_llm(fala)
        origem = llm.descricao()
    except llm.LLMIndisponivel:
        post = _heuristica(tl, fala)
    post["texto"] = "\n\n".join(x for x in (post["titulo"], post["descricao"], " ".join(post["hashtags"])) if x)
    post["origem"] = origem
    return post


def salvar(post, video):
    """Grava o texto num .txt com o mesmo nome do vídeo e devolve o caminho."""
    arq = video.with_suffix(".txt")
    arq.write_text(f"TÍTULO\n{post['titulo']}\n\nDESCRIÇÃO\n{post['descricao']}\n\nHASHTAGS\n"
                   f"{' '.join(post['hashtags'])}\n\nPARA COPIAR E COLAR\n{post['texto']}\n", encoding="utf-8")
    return arq
