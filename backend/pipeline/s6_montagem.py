"""Etapa 6 · VISION · Montagem e efeitos.

Põe os acabamentos na faixa Destaques (título de abertura, zoom quando começa
um assunto novo, selos nas palavras fortes, carimbo nas pesadas, flash em cada
troca de cena, zoom alternado nos cortes secos para dar ritmo). Com a imagem
pronta, a V.E.R.O.N.I.C.A. põe os efeitos sonoros no quadro de cada mudança
(backend/sonoplastia.py). No fim, confere a edição com as regras de editor
profissional (backend/editor.py).
"""
import re

from .. import acompanhar, censura, editor, graficos, postagem, sonoplastia, tendencias, texto, timeline

AGENTE = "vision"
CORES_SELO = ["#ffd23f", "#3ddc97", "#22d3ee", "#ff9f43", "#ff5fa2"]


def _palavras_saida(tl):
    return [w for c in timeline.faixa(tl, "legendas")["clipes"] for w in c.get("palavras", [])]


GANCHO_FIM = 2.6           # segundos que o gancho fica na tela


def linhas_do_gancho(gancho):
    """O gancho do título em 1 ou 2 linhas para a tela, sem emoji: (linhas, palavra colorida)."""
    ps = re.sub(r"[^\w\s!?.,%$-]", " ", str(gancho)).split()
    if not ps:
        return [], ""
    corte = len(ps)
    if len(" ".join(ps)) > 18 and len(ps) > 1:             # duas linhas de tamanho parecido
        corte = min(range(1, len(ps)), key=lambda k: abs(len(" ".join(ps[:k])) - len(" ".join(ps[k:]))))
    linhas = [" ".join(ps[:corte])] + ([" ".join(ps[corte:])] if ps[corte:] else [])
    return linhas, max((texto.limpar_palavra(p) for p in ps), key=len)


def efeitos_sonoros(ctx):
    """V.E.R.O.N.I.C.A. põe cada efeito sonoro no quadro da mudança que o olho vê."""
    tl, quem = ctx.tl, "veronica"
    forca = sonoplastia.forca_de(tl["audio"])
    ctx.tarefa(quem, "Pondo os efeitos sonoros")
    plano = sonoplastia.replanejar(tl, ctx.pasta / "audio16k.wav")
    if plano:
        ctx.cartao(quem, "efeitos", "Efeitos sonoros")
        for som in sorted({c["som"] for c in plano}):
            n = sum(1 for c in plano if c["som"] == som)
            ctx.item(quem, "efeitos", id=f"som_{som}", label=sonoplastia.SONS[som][0], detalhe=f"{n}×")
        for c in plano:
            ctx.checar()
            ctx.clipe(quem, "audio", c, de={"cartao": "efeitos", "item": f"som_{c['som']}"})
        ctx.cartao(quem, "efeitos", "Efeitos sonoros", estado="fechar")
    tl["ondas"]["efeitos"] = sonoplastia.onda(tl)
    ctx.ev("onda", quem, faixa="efeitos", **tl["ondas"]["efeitos"])
    nome = sonoplastia.FORCAS[forca]["nome"].lower()
    ctx.log(f"{len(plano)} efeitos sonoros ({nome}), cada um no quadro da imagem." if plano else
            f"Sem efeitos sonoros ({nome}).", "ok" if plano or forca == "desligado" else "aviso", quem)
    ctx.tarefa(quem, "Concluído", estado="livre")
    return len(plano)


def executar(ctx):
    tl = ctx.tl
    dur = tl["projeto"]["duracao"]
    estilo = tl["estilo"]
    ctx.cartao(AGENTE, "montagem", "Montagem")
    if estilo.get("seguir_acao", True) and tl["apresentador"].get("layout") == "live":
        ctx.tarefa(AGENTE, "Vendo onde está a ação na tela do jogo")
        try:
            n = acompanhar.planejar(tl)
            ctx.log(f"O recorte do jogo acompanha a ação: muda de lugar {n} vez(es)." if n else
                    "A ação fica no meio da tela: o recorte do jogo não precisa se mexer.", "ok", AGENTE)
        except Exception as e:  # noqa: BLE001 - sem isto o corte sai com o recorte parado, como antes
            tl["apresentador"]["live"].pop("caminho", None)
            ctx.log(f"Não deu para seguir a ação ({str(e)[:80]}). O recorte do jogo fica parado.", "aviso", AGENTE)
    fx = []
    cenas = timeline.janelas_de_cena(tl)

    linhas = tl["roteiro"].get("titulo") or []
    live = tl["apresentador"].get("layout") == "live"
    if tl["audio"].get("censura", True):
        linhas = [censura.mascarar(x) for x in linhas]
    # o texto para postar sai agora: o gancho do título é o mesmo que aparece na tela
    pesquisa = tendencias.para_o_corte(ctx.projeto, postagem.jogo_do_corte(tl, ctx.projeto))
    tl["postagem"] = postagem.gerar(tl, ctx.projeto, pesquisa, postagem.titulos_usados())
    if tl["postagem"].get("tema"):
        ctx.log(f"Título com uma busca em alta que combina com o corte: “{tl['postagem']['jogo']} {tl['postagem']['tema']}”.", "ok",
                tendencias.AGENTE)
    if live and estilo.get("gancho_tela", True) and dur > GANCHO_FIM + 2:
        na_tela, colorida = linhas_do_gancho(tl["postagem"]["gancho"])
        if na_tela:
            fx.append({"tipo": "gancho", "inicio": 0.0, "fim": GANCHO_FIM, "texto": "\n".join(na_tela), "destaque": colorida,
                       "y": round(tl["apresentador"]["live"]["cam_altura"] + 0.014, 4), "escala": graficos.escala_do_titulo(na_tela, 1.4),
                       "label": "Gancho na tela"})
    if estilo.get("titulo_abertura", True) and linhas and not live:   # na live o título cobriria a webcam
        fim = min(2.9, dur * 0.5, (cenas[0][0] - 0.1) if cenas else 99)
        if fim > 1.0:
            fx.append({"tipo": "titulo", "inicio": 0.0, "fim": round(fim, 3), "texto": "\n".join(linhas),
                       "destaque": tl["roteiro"].get("destaque", ""), "label": "Título de abertura"})

    for s in tl["roteiro"]["secoes"][1:]:                     # zoom quando começa um assunto novo
        t = s["inicio"]
        if any(a - 0.2 <= t <= b for a, b in cenas):
            continue
        prox = min([a for a, _ in cenas if a > t] + [s["fim"], t + 2.2])
        if prox - t >= 0.8:
            fx.append({"tipo": "zoom", "inicio": round(t, 3), "fim": round(prox, 3), "escala": 1.12,
                       "label": f"Zoom: {s['titulo']}"})

    # ritmo de editor: zoom alternado nos cortes secos e nenhum trecho parado demais
    ocupados = [(f["inicio"], f["fim"]) for f in fx if f["tipo"] in ("zoom", "titulo")]
    ritmo = editor.zooms_de_ritmo(timeline.faixa(tl, "apresentador")["clipes"], cenas, ocupados, dur)
    fx += ritmo
    if ritmo:
        ctx.log(f"Ritmo de short: {len(ritmo)} zoom(s) nos cortes secos e nos trechos parados.", "ok", AGENTE)

    palavras = _palavras_saida(tl) if estilo.get("selos", False) else []
    ultimo_selo, carimbos, ja_selados = -10.0, 0, set()
    for k, s in enumerate(tl["roteiro"]["secoes"]):
        alvo = {texto.normalizar(e) for e in s.get("enfase", [])}
        candidatas = [w for w in palavras if s["inicio"] <= w["i"] < s["fim"]]
        for w in candidatas:
            n = texto.normalizar(texto.limpar_palavra(w["p"]))
            if n in texto.NEGATIVAS and carimbos < 2 and w["i"] > 3.0:
                fx.append({"tipo": "carimbo", "inicio": round(w["i"], 3), "fim": round(min(dur, w["i"] + 1.3), 3),
                           "texto": texto.limpar_palavra(w["p"]).upper() + "!", "label": "Carimbo"})
                carimbos += 1
                break
        for w in candidatas:
            n = texto.normalizar(texto.limpar_palavra(w["p"]))
            if (n in alvo or n in texto.FORTES) and w["i"] - ultimo_selo > 2.5 and w["i"] > 3.0 and n not in ja_selados:
                ja_selados.add(n)
                fx.append({"tipo": "selo", "inicio": round(w["i"], 3), "fim": round(min(dur, w["i"] + 1.6), 3),
                           "texto": texto.limpar_palavra(w["p"]).upper(), "cor": CORES_SELO[k % len(CORES_SELO)],
                           "label": "Selo"})
                ultimo_selo = w["i"]
                break

    for a, _ in cenas:
        fx.append({"tipo": "flash", "inicio": round(a, 3), "fim": round(min(dur, a + 0.2), 3), "label": "Flash"})

    fx.sort(key=lambda f: (f["inicio"], f["tipo"]))
    for f in fx:
        ctx.checar()
        f["id"] = timeline.proximo_id(tl, "x")
        ctx.item(AGENTE, "montagem", id=f["id"], label=f.get("texto", f["label"]).replace("\n", " ")[:40], detalhe=f["tipo"])
        ctx.clipe(AGENTE, "destaques", f, de={"cartao": "montagem", "item": f["id"]})
    ctx.cartao(AGENTE, "montagem", "Montagem", estado="fechar")

    n_sons = efeitos_sonoros(ctx)

    ctx.cartao(AGENTE, "conferencia", "Conferência")
    ctx.tarefa(AGENTE, "Conferindo a edição")
    checks = conferir(tl)
    tl["conferencia"] = checks
    for c in checks:
        ctx.ev("checagem", AGENTE, checagem=c)
    ok = sum(1 for c in checks if c["ok"])
    ctx.log(f"Conferência: {ok} de {len(checks)} itens ok.", "ok" if ok == len(checks) else "aviso", AGENTE)
    return f"{len(fx)} destaques · {n_sons} efeitos sonoros · conferência {ok}/{len(checks)}"


def conferir(tl):
    dur = tl["projeto"]["duracao"]
    ap = timeline.faixa(tl, "apresentador")["clipes"]
    buracos = sum(1 for a, b in zip(ap, ap[1:]) if b["inicio"] - a["fim"] > 0.01)
    cobre = bool(ap) and ap[0]["inicio"] <= 0.01 and abs(ap[-1]["fim"] - dur) < 0.05 and buracos == 0
    leg = timeline.faixa(tl, "legendas")["clipes"]
    sobrepostas = sum(1 for a, b in zip(leg, leg[1:]) if b["inicio"] < a["fim"] - 0.01)
    longas = [c for c in leg if len(c["texto"]) > 26]
    cenas = timeline.janelas_de_cena(tl)
    lufs = tl["audio"].get("voz_lufs")
    alvo = tl["audio"].get("alvo_lufs", -14)
    forca = sonoplastia.forca_de(tl["audio"])
    batem = [c for c in sonoplastia.efeitos_da(tl) if not c["som"].startswith("subida")]
    esperado = 0 if forca == "desligado" else max(1, int(dur / sonoplastia.FORCAS[forca]["cada"] * 0.6))
    return [
        {"id": "apresentador", "label": "Apresentador do começo ao fim, sem buracos", "ok": cobre,
         "detalhe": f"{len(ap)} trechos" + (f", {buracos} buracos" if buracos else "")},
        {"id": "legendas", "label": "Legendas casando com a fala", "ok": sobrepostas == 0 and (bool(leg) or not tl["transcricao"]["palavras"]),
         "detalhe": f"{len(leg)} blocos" + (f", {sobrepostas} sobrepostos" if sobrepostas else "")},
        {"id": "textos", "label": "Todos os textos cabem na tela", "ok": not longas,
         "detalhe": "ok" if not longas else f"{len(longas)} legenda(s) longa(s)"},
        {"id": "gancho", "label": "Rosto visível no gancho (sem cena nos 2,5 s iniciais)",
         "ok": not cenas or cenas[0][0] >= 2.5, "detalhe": f"primeira cena em {cenas[0][0]:.1f} s" if cenas else "sem cenas"},
        {"id": "volume", "label": f"Volume da voz e da trilha (alvo {alvo:.0f} LUFS)",
         "ok": tl["audio"]["musica_db"] <= -8, "detalhe": (f"voz em {lufs:.1f} LUFS" if lufs is not None else "voz sem medida")
         + f", trilha {tl['audio']['musica_db']:.0f} dB, abaixando na fala"},
        {"id": "efeitos", "label": "Efeitos sonoros no quadro da imagem", "ok": len(batem) >= esperado,
         "detalhe": "desligados em Configurações" if forca == "desligado" else
         f"{len(batem)} efeitos, um a cada {dur / max(1, len(batem)):.1f} s"},
        {"id": "duracao", "label": "Duração final", "ok": dur > 1,
         "detalhe": f"{dur:.1f} s em 1080×1920, 30 fps"},
    ] + editor.regras_da_conferencia(tl)
