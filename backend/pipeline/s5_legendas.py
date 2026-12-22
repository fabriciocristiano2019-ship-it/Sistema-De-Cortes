"""Etapa 5 · JOCASTA · Legendas sincronizadas.

Transforma a transcrição em blocos curtos de legenda (poucas palavras cada,
quebrados na pontuação e nas pausas), já na linha do tempo editada, cada
palavra com o seu tempo, para a que está sendo falada acender.
"""
import re

from .. import censura, editor, texto, timeline

AGENTE = "jocasta"
MAX_CARACTERES = 22


def blocos(palavras_saida, por_bloco=3):
    """Agrupa as palavras (no tempo do vídeo final) em blocos de legenda."""
    out, atual = [], []

    def fechar():
        if atual:
            out.append(list(atual))
            atual.clear()

    for w in palavras_saida:
        if atual:
            gap = w["i"] - atual[-1]["f"]
            chars = sum(len(x["p"]) + 1 for x in atual) + len(w["p"])
            if gap > 0.35 or len(atual) >= por_bloco or chars > MAX_CARACTERES:
                fechar()
        atual.append(w)
        if re.search(r"[.!?…,;:]$", w["p"]):
            fechar()
    fechar()
    legendas = []
    for ws in out:
        ini = ws[0]["i"]
        fim = max(ws[-1]["f"], ini + 0.3)
        legendas.append({"inicio": round(ini, 3), "fim": round(fim, 3),
                         "texto": " ".join(re.sub(r"[,;:]$", "", w["p"]) for w in ws),
                         "palavras": [{"p": re.sub(r"[,;:]$", "", w["p"]), "i": round(w["i"], 3), "f": round(w["f"], 3)}
                                      for w in ws],
                         "frase": ws[0].get("frase")})
    for a, b in zip(legendas, legendas[1:]):   # sem piscar entre blocos ditos em seguida
        if 0 < b["inicio"] - a["fim"] < 0.25:
            a["fim"] = b["inicio"]
        if a["fim"] > b["inicio"]:
            a["fim"] = b["inicio"]
    return legendas


def executar(ctx):
    tl = ctx.tl
    palavras = tl["transcricao"]["palavras"]
    if not palavras:
        ctx.log("Sem transcrição, sem legendas. Instale o faster-whisper para ter legendas.", "aviso", AGENTE)
        return "sem transcrição"
    ctx.cartao(AGENTE, "legendas", "Legendas sincronizadas")
    ctx.tarefa(AGENTE, "Encaixando cada palavra no vídeo editado")
    cortes = timeline.Cortes(tl["cortes"])
    frases = texto.frases(palavras)
    frase_de = {}
    for f in frases:
        for w in f["palavras"]:
            frase_de[w["idx"]] = f["id"]
    saida = []
    for i, w in enumerate(palavras):
        oi, of = cortes.para_saida(w["i"]), cortes.para_saida(w["f"])
        if oi is None and of is None:
            continue                                     # dita num trecho que foi cortado
        if editor.e_vicio(w["p"]):
            continue                                     # "hum", "ahn": não vira legenda
        oi = oi if oi is not None else cortes.para_saida_proximo(w["i"])
        of = of if of is not None else cortes.para_saida_proximo(w["f"])
        if of - oi < 0.04:
            of = oi + 0.08
        saida.append({"p": w["p"], "i": oi, "f": of, "frase": frase_de.get(i)})
    tl["audio"]["bips"] = []
    if tl["audio"].get("censura", True):                 # palavrão: bip na voz e "p***" na legenda
        tl["audio"]["bips"] = censura.bips(saida, tl["projeto"]["duracao"])
        for w in saida:
            w["p"] = censura.mascarar(w["p"])
        n = len(tl["audio"]["bips"])
        if n:
            ctx.log(f"{n} palavrão(ões) com bip na voz e *** na legenda.", "ok", AGENTE)
    usadas = {w["frase"] for w in saida}
    for f in frases:
        if f["id"] in usadas:
            ctx.item(AGENTE, "legendas", id=f["id"], label=censura.mascarar(f["texto"])[:80])
    por_bloco = int(tl["estilo"].get("palavras_por_legenda") or 3)
    for b in blocos(saida, por_bloco):
        ctx.checar()
        clipe = {"id": timeline.proximo_id(tl, "l"), **b}
        ctx.clipe(AGENTE, "legendas", clipe, de={"cartao": "legendas", "item": b["frase"]} if b["frase"] else None)
    n = len(timeline.faixa(tl, "legendas")["clipes"])
    ctx.log(f"{n} legendas, {len(saida)} palavras no tempo certo.", "ok", AGENTE)
    ctx.cartao(AGENTE, "legendas", "Legendas sincronizadas", estado="fechar")
    return f"{n} legendas"
