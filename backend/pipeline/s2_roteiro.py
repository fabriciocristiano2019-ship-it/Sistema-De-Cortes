"""Etapa 2 · K.A.R.E.N. · Roteiro e segmentos por assunto.

Divide a fala em assuntos (com o modelo de linguagem quando há um no .env;
senão, pelas pausas e palavras de ligação), escreve o título de abertura e
corta os silêncios: o vídeo bruto cai na faixa do apresentador e cada pausa
sai na frente do dono, um corte de tesoura por vez.
"""
import json

from .. import editor, llm, texto, timeline
from ..config import FPS

AGENTE = "karen"


def q(t):
    """Encaixa no quadro mais próximo, para nenhum corte cair entre dois quadros."""
    return round(round(float(t) * FPS) / FPS, 4)


def _titulo(chaves, falado):
    """Um título de assunto a partir das palavras-chave: um par falado junto fica junto ("Inteligência artificial")."""
    ps = [texto.limpar_palavra(p) for p in falado.split()]
    baixas = [p.lower() for p in ps]
    for a in chaves[:3]:
        for b in chaves[:3]:
            for i in range(len(baixas) - 1):
                if a != b and baixas[i] == a.lower() and baixas[i + 1] == b.lower():
                    return f"{ps[i]} {ps[i + 1]}".capitalize()
    return chaves[0].capitalize()


def _heuristica(frases, total):
    secoes, atual = [], []
    for f in frases:
        if atual:
            dur = atual[-1]["f"] - atual[0]["i"]
            gap = f["i"] - atual[-1]["f"]
            if (dur >= 6.0 and (gap >= 0.55 or texto.comeca_com_marcador(f["texto"]))) or dur >= 15.0:
                secoes.append(atual)
                atual = []
        atual.append(f)
    if atual:
        secoes.append(atual)
    out = []
    for k, fs in enumerate(secoes):
        textos = [f["texto"] for f in fs]
        chaves = texto.palavras_chave(textos, 3)
        todas = " ".join(textos)
        if k == 0:
            titulo = "Gancho"
        elif k == len(secoes) - 1 and any(texto.normalizar(c) in todas.lower() for c in texto.CTA):
            titulo = "Chamada final"
        elif chaves:
            titulo = _titulo(chaves, todas)
        else:
            titulo = f"Parte {k + 1}"
        enfase = [texto.limpar_palavra(p) for f in fs for p in f["texto"].split()
                  if texto.normalizar(texto.limpar_palavra(p)) in texto.FORTES]
        resumo = fs[0]["texto"]
        out.append({"titulo": titulo, "frases": [f["id"] for f in fs], "resumo": resumo[:110],
                    "palavras_chave": chaves, "enfase": enfase[:3]})
    return out


def _com_llm(ctx, frases):
    sistema = ("Você é um editor profissional de vídeos curtos verticais (TikTok, Reels, Shorts) em português "
               "do Brasil. Pensa em gancho nos 3 primeiros segundos, ritmo rápido, uma ideia por assunto e um final "
               "que fecha. Títulos curtos e fortes, sem clickbait mentiroso. Responda só com JSON.")
    pedido = (
        "Divida a fala abaixo em 3 a 7 seções por assunto, na ordem. Para cada seção: titulo (até 4 palavras), "
        "frases (lista dos ids, em ordem, cobrindo todas as frases), resumo (1 frase), palavras_chave (até 3, "
        "palavras que aparecem na fala), enfase (até 2 palavras faladas que merecem um selo na tela). "
        "Escreva também abertura: 2 linhas curtas (até 5 palavras cada) para o título que aparece nos "
        "primeiros segundos: é o gancho, tem que dar vontade de assistir até o fim (promessa, número, "
        "curiosidade ou dor de quem assiste), sem saudação. E destaque: a palavra da abertura que deve "
        "ficar colorida.\n"
        'Formato: {"abertura": ["...", "..."], "destaque": "...", "secoes": [{"titulo": "...", "frases": ["f1"], '
        '"resumo": "...", "palavras_chave": ["..."], "enfase": ["..."]}]}\n\nFala:\n'
        + json.dumps([{"id": f["id"], "texto": f["texto"]} for f in frases], ensure_ascii=False)
    )
    r = llm.pedir_json(sistema, pedido)
    ids = [f["id"] for f in frases]
    vistos = [i for s in r.get("secoes", []) for i in s.get("frases", [])]
    if vistos != ids:
        raise llm.LLMIndisponivel("As seções do modelo não cobrem a fala na ordem.")
    return r


def _abertura(frases):
    if not frases:
        return [], ""
    ps = [texto.limpar_palavra(p) for p in frases[0]["texto"].split()]
    ps = [p for p in ps if p]
    corte = min(len(ps), max(2, (len(ps) + 1) // 2), 5)
    l1, l2 = ps[:corte], ps[corte:corte + 5]
    linhas = [" ".join(l1)] + ([" ".join(l2) + ("…" if len(ps) > corte + 5 else "")] if l2 else [])
    fortes = [p for p in ps if texto.normalizar(p) in texto.FORTES]
    return linhas, (fortes[0] if fortes else (texto.palavras_chave([frases[0]["texto"]], 1) or [""])[0])


def _regioes(palavras, fala, manter, p, dur, ficam=()):
    """Trechos do bruto que ficam: a fala dos assuntos mantidos, com uma folga para respirar.

    ``ficam`` são as pausas com tiroteio (``cortes.pausas_com_acao``): sem fala, mas com ação.
    """
    if palavras:
        base = [(w["i"], w["f"]) for w in palavras if any(a - 0.05 <= w["i"] <= b + 0.05 for a, b in manter)]
    else:
        base = [(a, b) for a, b in fala if any(a < y and b > x for x, y in manter)]
    base += [(max(a, x), min(b, y)) for a, b in ficam for x, y in manter if a < y and b > x]
    if not p.get("cortar_silencios", True):
        base = [(a, b) for a, b in manter]
    base.sort()
    juntas = []
    lim = float(p.get("silencio_min", 0.45))
    for a, b in base:
        if juntas and a - juntas[-1][1] < lim:
            juntas[-1][1] = max(juntas[-1][1], b)
        else:
            juntas.append([a, b])
    folga = float(p.get("respiro", 0.12))
    out = []
    for a, b in juntas:
        a, b = max(0.0, a - folga), min(dur, b + folga)
        if out and a <= out[-1][1]:
            out[-1][1] = b
        else:
            out.append([a, b])
    regioes = []
    for a, b in out:
        a, b = q(a), q(b)
        if b - a >= 2 / FPS:
            regioes.append((a, b))
    return regioes or [(0.0, q(dur))]


def _emendar_assuntos(secoes, manter_ids):
    """[(ini, fim)] do bruto que fica. Assuntos seguidos viram um trecho só: a ação entre um e outro também fica."""
    manter, anterior_fica = [], False
    for s in secoes:
        fica = s["id"] in manter_ids
        if fica and anterior_fica:
            manter[-1] = (manter[-1][0], s["fonte_f"])
        elif fica:
            manter.append((s["fonte_i"], s["fonte_f"]))
        anterior_fica = fica
    return manter


def _tiroteio_sem_fala(ctx, palavras):
    """As pausas com ação que ficam. Num corte, o mapa vem do vídeo longo; numa live inteira, é medido aqui."""
    from .. import cortes                                # aqui dentro: o cortes.py também usa as etapas
    if not palavras:
        return []
    acao = ctx.projeto.get("acao")
    if not acao and ctx.tl["apresentador"].get("layout") == "live":
        acao = {"mapa": cortes.mapa_de_acao(ctx.caminho("audio16k.wav"))}
    if not acao:
        return []
    return cortes.pausas_com_acao(palavras, acao.get("mapa"), float(ctx.projeto.get("silencio_min", 0.45)),
                                  float(acao.get("inicio") or 0.0))


def executar(ctx):
    tl, p = ctx.tl, ctx.projeto
    dur = tl["fontes"]["principal"]["duracao"]
    palavras = tl["transcricao"]["palavras"]
    fala = tl["transcricao"].get("regioes_fala") or [(0.0, dur)]
    ctx.cartao(AGENTE, "roteiro", "Roteiro por assunto")
    ctx.tarefa(AGENTE, "Lendo a transcrição")

    frases = texto.frases(palavras) if palavras else [
        {"id": f"f{k + 1}", "i": a, "f": b, "texto": f"Trecho {k + 1}", "palavras": []} for k, (a, b) in enumerate(fala)]
    origem = "heurística local"
    abertura, destaque = _abertura(frases[editor.frases_do_gancho(frases, dur):] if palavras else frases)
    try:
        if not palavras:
            raise llm.LLMIndisponivel("sem transcrição")
        ctx.tarefa(AGENTE, f"Pedindo o roteiro ao modelo ({llm.descricao()})")
        r = _com_llm(ctx, frases)
        secoes_brutas = r["secoes"]
        abertura = [str(x) for x in (r.get("abertura") or abertura)][:2]
        destaque = str(r.get("destaque") or destaque)
        origem = llm.descricao()
    except llm.LLMIndisponivel as e:
        if llm.provedor() != "none" and palavras:
            ctx.log(f"Modelo indisponível ({e}). Usando a heurística local.", "aviso", AGENTE)
        secoes_brutas = _heuristica(frases, dur)
    por_id = {f["id"]: f for f in frases}
    secoes = []
    for k, s in enumerate(secoes_brutas):
        fs = [por_id[i] for i in s["frases"] if i in por_id]
        if not fs:
            continue
        secoes.append({"id": f"s{len(secoes) + 1}", "titulo": str(s.get("titulo") or f"Parte {k + 1}")[:40],
                       "resumo": str(s.get("resumo") or fs[0]["texto"])[:140],
                       "palavras_chave": [str(x) for x in (s.get("palavras_chave") or [])][:3],
                       "enfase": [str(x) for x in (s.get("enfase") or [])][:2],
                       "fonte_i": fs[0]["i"], "fonte_f": fs[-1]["f"], "frases": [f["id"] for f in fs]})
    ctx.log(f"Roteiro em {len(secoes)} assuntos ({origem}).", "ok", AGENTE)

    # uma duração alvo mantém os assuntos mais fortes (o gancho sempre fica)
    alvo = p.get("duracao_alvo")
    manter_ids = {s["id"] for s in secoes}
    if alvo and sum(s["fonte_f"] - s["fonte_i"] for s in secoes) > float(alvo) * 1.05:
        def nota(s):
            n = len(s["enfase"]) * 2 + len(s["palavras_chave"])
            return n / max(1.0, (s["fonte_f"] - s["fonte_i"]) / 10)
        manter_ids = {secoes[0]["id"]}
        usado = secoes[0]["fonte_f"] - secoes[0]["fonte_i"]
        for s in sorted(secoes[1:], key=nota, reverse=True):
            d = s["fonte_f"] - s["fonte_i"]
            if usado + d <= float(alvo):
                manter_ids.add(s["id"])
                usado += d
        ctx.log(f"Duração alvo {alvo:.0f} s: {len(manter_ids)} de {len(secoes)} assuntos ficam.", "info", AGENTE)
    mantidas = [s for s in secoes if s["id"] in manter_ids]
    manter = _emendar_assuntos(secoes, manter_ids)

    # olhar de editor: sem saudação no começo e sem vícios de fala ("hum", "ahn")
    palavras_corte, vicios = editor.tirar_vicios(palavras)
    n_saudacao = editor.frases_do_gancho(frases, dur) if palavras else 0
    inicio_gancho = frases[n_saudacao]["i"] if n_saudacao else 0.0
    if n_saudacao:
        palavras_corte = [w for w in palavras_corte if w["i"] >= inicio_gancho - 0.05]
        saudacao = " ".join(f["texto"] for f in frases[:n_saudacao])
        ctx.log(f"Gancho direto: a saudação “{saudacao[:60]}” sai, o vídeo abre em “{frases[n_saudacao]['texto'][:50]}”.",
                "ok", AGENTE)
    if vicios:
        ctx.log(f"{len(vicios)} vício(s) de fala viram corte seco: "
                + ", ".join(sorted({texto.limpar_palavra(w['p']).lower() for w in vicios}))[:80] + ".", "ok", AGENTE)

    # o take bruto vai para a linha do tempo, depois vem a tesoura
    ctx.tarefa(AGENTE, "Colocando o vídeo bruto na linha do tempo")
    ctx.ev("bruto", AGENTE, duracao=dur, de={"cartao": "bruto", "item": "principal"})
    if n_saudacao:
        manter = [(max(a, inicio_gancho - 0.05), b) for a, b in manter if b > inicio_gancho]
    ficam = _tiroteio_sem_fala(ctx, palavras_corte)
    if ficam:
        ctx.log(f"{len(ficam)} pausa(s) com ação ficam no corte ({sum(b - a for a, b in ficam):.1f} s de tiroteio, "
                "explosão ou perseguição sem fala).", "ok", AGENTE)
    regioes = _regioes(palavras_corte, fala, manter, p, dur, ficam)
    if p.get("cauda") and palavras_corte:                     # espera o desfecho: a risada depois da última palavra fica
        a, b = regioes[-1]
        regioes[-1] = (a, max(b, q(min(dur, b + float(p["cauda"])))))
    ctx.tarefa(AGENTE, "Cortando os silêncios")
    fora = lambda a, b: not any(a < y and b > x for x, y in manter)   # noqa: E731
    ant = 0.0
    n_cortes, tirado = 0, 0.0
    for a, b in regioes + [(q(dur), q(dur))]:
        if a - ant >= 1.5 / FPS:
            if any(ant <= w["i"] < a for w in vicios):
                motivo = "vício de fala"
            elif a <= inicio_gancho + 0.05 and n_saudacao:
                motivo = "saudação"
            elif fora(ant, a) and len(manter) < len(secoes):
                motivo = "fora do roteiro"
            else:
                motivo = "silêncio"
            ctx.ev("corte", AGENTE, ini=round(ant, 3), fim=round(a, 3), motivo=motivo)
            n_cortes += 1
            tirado += a - ant
        ant = b
    cortes = timeline.Cortes(regioes)
    tl["cortes"] = [[a, b] for a, b in regioes]
    tl["projeto"]["duracao"] = round(cortes.duracao, 3)
    timeline.faixa(tl, "apresentador")["clipes"] = cortes.clipes()
    ctx.ev("cortes_fim", AGENTE, clipes=timeline.faixa(tl, "apresentador")["clipes"], duracao=tl["projeto"]["duracao"],
           cortes=tl["cortes"])
    ctx.log(f"{n_cortes} cortes, {tirado:.1f} s de silêncio fora. Vídeo final com {cortes.duracao:.1f} s.", "ok", AGENTE)

    ctx.tarefa(AGENTE, "Separando por assunto")
    for s in mantidas:
        s["inicio"] = round(cortes.para_saida_proximo(s["fonte_i"]), 3)
        s["fim"] = round(cortes.para_saida_proximo(s["fonte_f"]), 3)
        ctx.item(AGENTE, "roteiro", id=s["id"], label=s["titulo"], detalhe=s["resumo"])
    for a, b in zip(mantidas, mantidas[1:]):
        a["fim"] = b["inicio"]                  # os assuntos cobrem a linha do tempo inteira
    if mantidas:
        mantidas[0]["inicio"] = 0.0
        mantidas[-1]["fim"] = tl["projeto"]["duracao"]
    for s in mantidas:
        ctx.ev("secao", AGENTE, secao=s, de={"cartao": "roteiro", "item": s["id"]})
    tl["roteiro"].update({"titulo": abertura, "destaque": destaque, "secoes": mantidas, "origem": origem,
                          "gancho": frases[n_saudacao]["texto"] if frases else ""})
    ctx.cartao(AGENTE, "bruto", "Material bruto", estado="fechar")
    ctx.cartao(AGENTE, "roteiro", "Roteiro por assunto", estado="fechar")
    return f"{len(mantidas)} assuntos · {n_cortes} cortes · {cortes.duracao:.0f} s"
