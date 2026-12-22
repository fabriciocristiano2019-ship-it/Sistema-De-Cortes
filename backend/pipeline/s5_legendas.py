"""Etapa 5 · JOCASTA · Legendas sincronizadas.

Transforma a transcrição em blocos curtos de legenda (poucas palavras cada,
quebrados na pontuação e nas pausas), já na linha do tempo editada, cada
palavra com o seu tempo, para a que está sendo falada acender.
"""
import re

from .. import censura, editor, texto, timeline

AGENTE = "jocasta"
MAX_CARACTERES = 22


# Palavras que puxam a próxima: "OLHA O" / "QUE ACONTECEU" lê pior do que "OLHA" / "O QUE ACONTECEU"
LIGACAO = set("""a as o os um uma uns umas de do da dos das no na nos nas em num numa e ou que se por pelo pela pra pro para com
sem ao aos à às é eu tu ele ela eles elas meu minha teu tua seu sua esse essa este esta mais muito tão não nem mas só""".split())
NA_TELA = 0.5             # segundos: menos que isto o olho não lê


def _melhor_quebra(ws, por_bloco):
    """Divide uma frase curta em blocos do jeito que lê melhor: sem palavra solta e sem terminar em "de", "que", "o"."""
    n = len(ws)
    melhor = [(0.0, 0)] + [(float("inf"), 0)] * n              # custo até aqui, onde começa o último bloco
    for b in range(1, n + 1):
        for a in range(max(0, b - por_bloco), b):
            tam = b - a
            if tam > 1 and sum(len(w["p"]) + 1 for w in ws[a:b]) - 1 > MAX_CARACTERES:
                continue
            custo = 1.0 + 0.1 * (por_bloco - tam)
            if tam == 1 and n > 1:
                custo += 1.2
            if b < n and texto.limpar_palavra(ws[b - 1]["p"]).lower() in LIGACAO:
                custo += 1.4
            dura = (ws[b]["i"] if b < n else ws[b - 1]["f"]) - ws[a]["i"]
            custo += 1.5 * max(0.0, NA_TELA - dura) / NA_TELA
            if melhor[a][0] + custo < melhor[b][0]:
                melhor[b] = (melhor[a][0] + custo, a)
    partes, b = [], n
    while b > 0:
        partes.append(ws[melhor[b][1]:b])
        b = melhor[b][1]
    return partes[::-1]


def blocos(palavras_saida, por_bloco=3):
    """Agrupa as palavras (no tempo do vídeo final) em blocos de legenda.

    Pontuação e pausa sempre fecham um bloco; dentro da frase, vale a melhor quebra para ler.
    """
    out, atual = [], []
    for w in palavras_saida:
        if atual and w["i"] - atual[-1]["f"] > 0.35:
            out += _melhor_quebra(atual, por_bloco)
            atual = []
        atual.append(w)
        if re.search(r"[.!?…,;:]$", w["p"]):
            out += _melhor_quebra(atual, por_bloco)
            atual = []
    if atual:
        out += _melhor_quebra(atual, por_bloco)
    legendas = []
    for ws in out:
        ini = ws[0]["i"]
        fim = max(ws[-1]["f"], ini + NA_TELA)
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
        b["fim"] = min(b["fim"], round(tl["projeto"]["duracao"], 3))
        clipe = {"id": timeline.proximo_id(tl, "l"), **b}
        ctx.clipe(AGENTE, "legendas", clipe, de={"cartao": "legendas", "item": b["frase"]} if b["frase"] else None)
    n = len(timeline.faixa(tl, "legendas")["clipes"])
    ctx.log(f"{n} legendas, {len(saida)} palavras no tempo certo.", "ok", AGENTE)
    ctx.cartao(AGENTE, "legendas", "Legendas sincronizadas", estado="fechar")
    return f"{n} legendas"
