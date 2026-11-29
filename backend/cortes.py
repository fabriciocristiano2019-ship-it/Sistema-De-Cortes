"""Modo cortes · A.I.D.A. · Um vídeo longo vira N vídeos curtos.

A.I.D.A. ouve o vídeo inteiro uma vez (Whisper, ou a legenda .srt ao lado),
dá nota a cada trecho possível do tamanho pedido e fica com os N melhores,
sem sobrepor. Cada trecho é recortado para ``data/<projeto>/cortes/`` com a sua
parte da transcrição, e depois passa pelo pipeline inteiro como um vídeo
próprio: os agentes editam um corte de cada vez, na frente do dono.

A nota é local (sem chave de API) e olha para o que costuma prender quem
assiste: fala corrida, palavras fortes, os assuntos que mais aparecem no vídeo,
um começo que puxa (pergunta, número, "você") e um final que fecha a frase.
"""
from . import editor, ffmpeg, texto, timeline
from .pipeline import s1_audio

AGENTE = "aida"
FOLGA = 0.15          # segundos mantidos antes da primeira palavra e depois da última


def _norm(p):
    return texto.normalizar(texto.limpar_palavra(p))


def _nota(fs, chaves, alvo):
    """Nota de uma janela (lista de frases). Quanto maior, melhor o corte."""
    ws = [w for f in fs for w in f["palavras"]]
    dur = fs[-1]["f"] - fs[0]["i"]
    if dur <= 0 or not ws:
        return 0.0, {}
    falado = sum(w["f"] - w["i"] for w in ws)
    densidade = min(1.0, (len(ws) / dur) / 3.0)                  # ~3 palavras/s = fala corrida
    cobertura = min(1.0, falado / dur)
    normais = [_norm(w["p"]) for w in ws]
    fortes = sum(1 for p in normais if p in texto.FORTES or p in texto.NEGATIVAS)
    assunto = sum(1 for p in normais if p in chaves)
    primeira = fs[0]["texto"]
    gancho = 0.0
    if "?" in primeira:
        gancho += 0.5
    if any(c.isdigit() for c in primeira):
        gancho += 0.25
    if any(_norm(p) in ("voce", "voces", "seu", "sua") for p in primeira.split()):
        gancho += 0.25
    if texto.comeca_com_marcador(primeira):          # "então…", "mas…" no começo pede contexto
        gancho -= 0.3
    if editor.e_saudacao(primeira):                  # editor não abre um corte com "e aí pessoal"
        gancho -= 0.8
    vicios = sum(1 for w in ws if editor.e_vicio(w["p"]))
    fecha = 1.0 if fs[-1]["texto"].rstrip().endswith((".", "!", "?", "…")) else 0.0
    buracos = sum(max(0.0, b["i"] - a["f"] - 1.2) for a, b in zip(ws, ws[1:]))
    tamanho = 1.0 - min(1.0, abs(dur - alvo) / alvo)
    nota = (2.0 * densidade + 1.0 * cobertura + 0.35 * min(8, fortes) + 0.25 * min(10, assunto)
            + 1.2 * gancho + 0.6 * fecha + 0.8 * tamanho - 0.4 * buracos - 0.15 * min(10, vicios))
    return round(nota, 3), {"densidade": round(densidade, 2), "fortes": fortes, "assunto": assunto,
                            "gancho": round(gancho, 2), "fecha": bool(fecha)}


def escolher(palavras, n, alvo, total):
    """As N melhores janelas, sem sobrepor, de cerca de ``alvo`` segundos.

    Devolve [{ini, fim, nota, titulo, texto, motivos}] na ordem do vídeo.
    Sem palavras (sem fala ou sem transcrição), o vídeo é dividido em partes iguais.
    """
    n = max(1, int(n))
    alvo = float(alvo)
    fr = texto.frases(palavras)
    if not fr:
        passo = total / n
        return [{"ini": round(k * passo, 2), "fim": round(min(total, k * passo + alvo), 2), "nota": 0.0,
                 "titulo": f"Parte {k + 1}", "texto": "", "motivos": {}} for k in range(n)]
    chaves = {_norm(c) for c in texto.palavras_chave([f["texto"] for f in fr], 12)}
    candidatos = []
    for i in range(len(fr)):
        j = i
        while j < len(fr) and fr[j]["f"] - fr[i]["i"] < alvo * 0.8:
            j += 1
        if j >= len(fr):
            j = len(fr) - 1
            if fr[j]["f"] - fr[i]["i"] < min(alvo * 0.5, total * 0.8):
                break
        if fr[j]["f"] - fr[i]["i"] > alvo * 1.5:        # uma frase longa demais: pula este começo
            continue
        fs = fr[i:j + 1]
        nota, motivos = _nota(fs, chaves, alvo)
        candidatos.append((nota, fs, motivos))
    candidatos.sort(key=lambda c: -c[0])
    escolhidos = []
    for nota, fs, motivos in candidatos:
        ini, fim = fs[0]["i"], fs[-1]["f"]
        if any(ini < e["fim"] + 3 and fim > e["ini"] - 3 for e in escolhidos):
            continue
        textos = [f["texto"] for f in fs]
        kw = texto.palavras_chave(textos, 2)
        titulo = " · ".join(k.capitalize() for k in kw) if kw else f"Trecho {len(escolhidos) + 1}"
        escolhidos.append({"ini": round(ini, 3), "fim": round(fim, 3), "nota": nota, "titulo": titulo,
                           "texto": " ".join(textos)[:160], "motivos": motivos})
        if len(escolhidos) == n:
            break
    return sorted(escolhidos, key=lambda e: e["ini"])


def _mmss(t):
    t = int(round(t))
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def preparar(ctx, n, alvo):
    """Transcreve o vídeo longo, escolhe os N momentos e recorta cada um.

    Devolve um subprojeto por corte, pronto para o ``pipeline.executar``.
    """
    p = ctx.projeto
    entrada = s1_audio._caminho(p["entrada"])
    if not entrada.exists():
        raise FileNotFoundError(f"Coloque o vídeo em {p['entrada']}.")
    info = ffmpeg.info(entrada)
    ctx.tarefa(AGENTE, f"Ouvindo o vídeo inteiro ({_mmss(info['duracao'])})")
    ctx.log(f"Modo cortes: {n} vídeos de ~{alvo:.0f} s a partir de {entrada.name} ({_mmss(info['duracao'])}).",
            agente=AGENTE)

    # 1. ouvir o vídeo inteiro uma vez
    palavras = []
    srt = next((entrada.with_suffix(s) for s in (".srt", ".vtt") if entrada.with_suffix(s).exists()), None)
    ctx.cartao(AGENTE, "transcricao", "Ouvindo o vídeo longo")
    if srt:
        palavras = s1_audio._srt(srt)
        ctx.log(f"Usando a legenda {srt.name}.", agente=AGENTE)
    elif info["tem_audio"]:
        wav = ctx.caminho("audio16k_longo.wav")
        ffmpeg.rodar(["-i", entrada, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav])
        try:
            palavras, idioma = s1_audio._whisper(ctx, wav, p.get("idioma"))
            p["idioma"] = idioma or p.get("idioma")
        except ImportError:
            ctx.log("Sem o faster-whisper, a A.I.D.A. não consegue ouvir as falas: vou dividir o vídeo em partes iguais.",
                    "aviso", AGENTE)
    ctx.cartao(AGENTE, "transcricao", "Ouvindo o vídeo longo", estado="fechar")
    ctx.checar()

    # 2. escolher os momentos
    ctx.tarefa(AGENTE, "Escolhendo os melhores momentos")
    escolhidos = escolher(palavras, n, alvo, info["duracao"])
    if len(escolhidos) < n:
        ctx.log(f"O vídeo só rende {len(escolhidos)} corte(s) de ~{alvo:.0f} s sem repetir trecho.", "aviso", AGENTE)
    ctx.cartao(AGENTE, "cortes", "Melhores momentos")
    pasta = ctx.caminho("cortes", "x").parent
    planos = []
    for k, e in enumerate(escolhidos, 1):
        ctx.checar()
        ini = max(0.0, e["ini"] - FOLGA)
        fim = min(info["duracao"], e["fim"] + FOLGA)
        arquivo = pasta / f"corte_{k}.mp4"
        ctx.tarefa(AGENTE, f"Recortando o corte {k} ({_mmss(ini)}–{_mmss(fim)})")
        ffmpeg.rodar(["-ss", f"{ini:.3f}", "-i", entrada, "-t", f"{fim - ini:.3f}",
                      "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p",
                      "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", arquivo])
        trecho = [{"p": w["p"], "i": round(w["i"] - ini, 3), "f": round(w["f"] - ini, 3)}
                  for w in palavras if w["i"] >= ini - 0.01 and w["f"] <= fim + 0.01]
        transcricao = pasta / f"corte_{k}.json"
        timeline.salvar_json(transcricao, {"palavras": trecho, "idioma": p.get("idioma") or "pt",
                                           "origem": f"transcrição do vídeo longo ({_mmss(ini)}–{_mmss(fim)})"})
        thumb = pasta / f"corte_{k}.jpg"
        ffmpeg.extrair_quadro(arquivo, min(1.5, (fim - ini) / 3), thumb, 360)
        plano = {"n": k, "ini": round(ini, 2), "fim": round(fim, 2), "titulo": e["titulo"], "nota": e["nota"],
                 "texto": e["texto"], "motivos": e["motivos"], "thumb": ctx.url(thumb),
                 "arquivo": str(arquivo), "transcricao": str(transcricao)}
        planos.append(plano)
        ctx.item(AGENTE, "cortes", id=f"corte{k}", label=f"Corte {k} · {e['titulo']}", thumb=plano["thumb"],
                 detalhe=f"{_mmss(ini)}–{_mmss(fim)} · nota {e['nota']:.1f}")
    ctx.ev("cortes_plano", AGENTE, cortes=[{x: pl[x] for x in ("n", "ini", "fim", "titulo", "nota", "texto", "thumb")}
                                           for pl in planos])
    ctx.cartao(AGENTE, "cortes", "Melhores momentos", estado="fechar")
    ctx.tarefa(AGENTE, f"{len(planos)} cortes prontos para editar", estado="livre")
    return planos


def sub_projeto(projeto, plano):
    """O projeto de um corte: mesmo estilo e áudio, com o próprio vídeo e a própria transcrição."""
    sub = {**projeto, "estilo": dict(projeto.get("estilo", {})), "audio": dict(projeto.get("audio", {}))}
    sub["nome"] = f"{projeto['nome']} · corte {plano['n']}"
    sub["entrada"] = plano["arquivo"]
    sub["transcricao"] = plano["transcricao"]
    sub["cortes"] = {"quantidade": 1, "duracao": projeto.get("cortes", {}).get("duracao", 45)}
    sub["duracao_alvo"] = None
    sub.pop("demo", None)
    return sub

