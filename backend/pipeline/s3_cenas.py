"""Etapa 3 · E.D.I.T.H. · Seleção de cenas de apoio.

Organiza os takes de input/broll (o nome é a etiqueta: um arquivo chamado
``relogio-tempo-horas.mp4`` combina com um assunto sobre tempo), escolhe um por
assunto e solta na linha do tempo no momento exato em que a palavra é falada.
Um assunto sem take que combine ganha uma cena gerada, para nada ficar sem
imagem. Enquanto uma cena está na tela, o apresentador vai para o cartão.
"""
from pathlib import Path

from PIL import Image

from .. import config, ffmpeg, graficos, texto, timeline

AGENTE = "edith"
CENA_MAX, CENA_MIN = 3.6, 1.5


def _pasta(rel):
    p = Path(rel)
    return p if p.is_absolute() else config.RAIZ / p


def _tags(nome):
    return {texto.raiz(t) for t in Path(nome).stem.replace("_", "-").split("-") if len(texto.normalizar(t)) >= 2}


def _rotulo(nome):
    partes = Path(nome).stem.replace("_", "-").split("-")
    return " ".join(partes[:2]).capitalize()


def executar(ctx):
    tl, p = ctx.tl, ctx.projeto
    ctx.cartao(AGENTE, "cenas", "Takes por assunto")
    ctx.tarefa(AGENTE, "Abrindo a pasta de cenas de apoio")
    pasta = _pasta(p.get("pasta_broll") or "input/broll")
    arquivos = sorted(f for f in pasta.glob("*") if f.suffix.lower() in config.VIDEO_EXT | config.IMAGEM_EXT) \
        if pasta.exists() else []
    acervo = []
    for k, f in enumerate(arquivos):
        ctx.checar()
        thumb = ctx.caminho("miniaturas", f"broll_{k + 1}.jpg")
        if f.suffix.lower() in config.VIDEO_EXT:
            dur = ffmpeg.info(f)["duracao"]
            ffmpeg.extrair_quadro(f, min(1.0, dur / 2), thumb, 240)
            tipo, detalhe = "video", f"{dur:.1f} s"
        else:
            graficos.miniatura(Image.open(f).convert("RGB")).save(thumb, quality=85)
            tipo, detalhe, dur = "imagem", "imagem", None
        m = {"id": f"b{k + 1}", "nome": f.name, "label": _rotulo(f.name), "caminho": str(f), "url": ctx.url(f),
             "thumb": ctx.url(thumb), "tipo": tipo, "duracao": dur, "tags": sorted(_tags(f.name))}
        acervo.append(m)
        ctx.item(AGENTE, "cenas", id=m["id"], label=m["label"], thumb=m["thumb"], detalhe=detalhe)
    if not acervo:
        ctx.log("Nenhuma cena de apoio em " + str(pasta.relative_to(config.RAIZ) if pasta.is_relative_to(config.RAIZ) else pasta)
                + ": vou gerar cenas com o assunto de cada trecho.", "aviso", AGENTE)

    cortes = timeline.Cortes(tl["cortes"])
    palavras = tl["transcricao"]["palavras"]
    usados, fim_anterior, n_geradas = set(), -1.0, 0
    ctx.tarefa(AGENTE, "Casando cada assunto com uma cena")
    for k, s in enumerate(tl["roteiro"]["secoes"]):
        ctx.checar()
        if s["fim"] - s["inicio"] < CENA_MIN + 1.2:
            continue
        escolha, quando = None, None
        falas = [w for w in palavras if s["fonte_i"] - 0.05 <= w["i"] <= s["fonte_f"] + 0.05]
        chaves_s = {texto.raiz(c) for c in s["palavras_chave"]}
        melhor = None
        for w in falas:                       # a palavra falada mais forte que dá nome a um take
            r = texto.raiz(texto.limpar_palavra(w["p"]))
            if len(r) < 3 or not texto.conteudo(w["p"]):
                continue
            m = next((m for m in acervo if m["id"] not in usados and r in m["tags"]), None)
            if m:
                nota = 1 + 2 * (texto.normalizar(texto.limpar_palavra(w["p"])) in texto.FORTES) + (r in chaves_s)
                if melhor is None or nota > melhor[0]:
                    melhor = (nota, m, w)
        if melhor:
            escolha, quando = melhor[1], cortes.para_saida(melhor[2]["i"])
        if escolha is None:
            chaves = {texto.raiz(c) for c in s["palavras_chave"]}
            escolha = next((m for m in acervo if m["id"] not in usados and chaves & set(m["tags"])), None)
        if escolha is None:
            n_geradas += 1
            interno = s["titulo"] in ("Gancho", "Chamada final") or s["titulo"].startswith("Parte ")
            img = graficos.cena("" if interno else s["titulo"], (s["palavras_chave"] or [s["titulo"]])[0], k)
            arq = ctx.caminho("cenas", f"cena_{s['id']}.png")
            img.save(arq)
            thumb = ctx.caminho("miniaturas", f"cena_{s['id']}.jpg")
            graficos.miniatura(img).save(thumb, quality=85)
            escolha = {"id": f"g{n_geradas}", "nome": arq.name, "label": f"Cena: {s['titulo']}", "caminho": str(arq),
                       "url": ctx.url(arq), "thumb": ctx.url(thumb), "tipo": "imagem", "duracao": None, "tags": [],
                       "gerada": True}
            acervo.append(escolha)
            ctx.item(AGENTE, "cenas", id=escolha["id"], label=escolha["label"], thumb=escolha["thumb"], detalhe="gerada")
        usados.add(escolha["id"])
        inicio = (quando if quando is not None else s["inicio"] + 0.8) - 0.2
        inicio = max(inicio, s["inicio"] + 0.3, fim_anterior + 0.6, 2.6 if k == 0 else 0.0)
        dur = min(CENA_MAX, s["fim"] - inicio - 0.3, escolha["duracao"] or CENA_MAX)
        if dur < CENA_MIN:
            continue
        clipe = {"id": timeline.proximo_id(tl, "c"), "inicio": round(inicio, 3), "fim": round(inicio + dur, 3),
                 "label": escolha["label"], "secao": s["id"], "fonte_in": 0.0,
                 "midia": {k2: escolha[k2] for k2 in ("id", "url", "tipo", "caminho", "duracao", "thumb")}}
        fim_anterior = clipe["fim"]
        ctx.clipe(AGENTE, "cenas", clipe, de={"cartao": "cenas", "item": escolha["id"]})
    tl["fontes"]["broll"] = acervo
    cobertura = sum(c["fim"] - c["inicio"] for c in timeline.faixa(tl, "cenas")["clipes"])
    total = tl["projeto"]["duracao"] or 1
    n = len(timeline.faixa(tl, "cenas")["clipes"])
    ctx.log(f"{n} cenas na linha do tempo, cobrindo {cobertura / total:.0%} do vídeo"
            + (f" ({n_geradas} geradas)." if n_geradas else "."), "ok", AGENTE)
    ctx.cartao(AGENTE, "cenas", "Takes por assunto", estado="fechar")
    return f"{n} cenas · {cobertura / total:.0%} do tempo"
