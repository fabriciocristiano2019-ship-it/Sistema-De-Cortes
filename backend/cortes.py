"""Modo cortes · A.I.D.A. · Um vídeo longo vira N vídeos curtos.

A.I.D.A. ouve o vídeo inteiro uma vez (Whisper, ou a legenda .srt ao lado),
dá nota a cada trecho possível do tamanho pedido e fica com os N melhores,
sem sobrepor. Cada trecho guarda onde começa e termina no arquivo original, com a sua
parte da transcrição, e passa pelo pipeline inteiro como um vídeo próprio: os agentes
editam um corte de cada vez, na frente do dono. Nada é recortado antes: o render lê
direto do original, uma codificação só.

A nota é local (sem chave de API). O que mais pesa é a AÇÃO (pedido do dono): o som do jogo
agitado (tiro, explosão, motor, batida, briga) e as palavras de ação na fala (tiro, mata, foge,
polícia, carro, kkk…). Depois vêm a fala corrida, um começo que puxa e um final que fecha a frase.
"""
from . import editor, ffmpeg, texto, timeline, transcricao
from .pipeline import s1_audio

AGENTE = "aida"

# Palavras de ação na fala (comparadas sem acento): o corte bom de gameplay tem tiro, luta, fuga, carro…
ACAO = ("tiro", "atira", "atirei", "atirou", "bala", "arma", "fuzil", "pistola", "sniper", "headshot", "mata",
        "matei", "matou", "mataram", "morre", "morri", "morreu", "explod", "explosao", "bomba", "granada", "corre",
        "corri", "fuga", "foge", "fugi", "fugir", "policia", "viatura", "perseguicao", "carro", "moto", "aviao",
        "helicoptero", "acelera", "bateu", "batida", "capotou", "luta", "briga", "soco", "porrada", "kill", "abate",
        "derrubei", "assalto", "roubo", "banco", "socorro", "cuidado", "caramba", "nossa", "kkk", "haha", "insano")
FOLGA = 0.15          # segundos mantidos antes da primeira palavra e depois da última


def _norm(p):
    return texto.normalizar(texto.limpar_palavra(p))


def _palavras_de_acao(normais):
    return sum(1 for p in normais if p and any(p.startswith(a) for a in ACAO))


def mapa_de_acao(wav, passo=1.0):
    """Quanto de ação tem cada segundo do vídeo, de 0 a 1, ouvindo o som do jogo.

    Tiro, explosão, motor, batida e briga deixam o som alto e cheio de "estalos" (mudanças bruscas).
    Lê o .wav aos poucos (serve para vídeo de 2 horas sem estourar a memória) e compara cada
    segundo com o resto do próprio vídeo: o mais agitado do vídeo vira 1, o mais calmo vira 0.
    """
    import wave

    import numpy as np
    try:
        arq = wave.open(str(wav), "rb")
    except (OSError, wave.Error):
        return []
    with arq:
        sr = arq.getframerate()
        bloco = max(1, int(sr * passo))
        altos, estalos = [], []
        while True:
            dados = arq.readframes(bloco)
            if not dados:
                break
            x = np.frombuffer(dados, dtype=np.int16).astype(np.float32) / 32768.0
            if arq.getnchannels() > 1:
                x = x.reshape(-1, arq.getnchannels()).mean(axis=1)
            if len(x) < sr * passo * 0.5:
                break
            rms = float(np.sqrt(np.mean(x ** 2)) + 1e-6)
            altos.append(20 * np.log10(rms))
            pedacos = np.abs(np.diff(x))                    # estalos: as subidas bruscas do som
            janelas = pedacos[: len(pedacos) // 400 * 400].reshape(-1, 400).mean(axis=1) if len(pedacos) >= 400 else pedacos
            estalos.append(float(np.sum(janelas > np.median(janelas) * 2.5)) / max(1, len(janelas)))
    if not altos:
        return []
    altos, estalos = np.array(altos), np.array(estalos)

    def escala(v):
        a, b = np.percentile(v, 10), np.percentile(v, 95)
        return np.clip((v - a) / max(1e-6, b - a), 0, 1)

    acao = 0.55 * escala(altos) + 0.45 * escala(estalos)
    suave = np.convolve(acao, np.ones(3) / 3, mode="same")    # ação dura alguns segundos, não um pico solto
    return [round(float(v), 3) for v in suave]


def acao_media(mapa, ini, fim):
    if not mapa:
        return 0.0
    a, b = max(0, int(ini)), min(len(mapa), int(fim) + 1)
    return sum(mapa[a:b]) / max(1, b - a) if b > a else 0.0


ACAO_FORTE = 0.6      # a partir daqui o som do jogo conta como ação de verdade (tiroteio, explosão, perseguição)
PAUSA_ACAO = 4.0      # segundos, no máximo, que uma pausa na fala fica no corte por causa da ação


def pausas_com_acao(palavras, mapa, silencio_min=0.35, inicio=0.0, maximo=PAUSA_ACAO):
    """[(ini, fim)] dentro das pausas da fala que ficam no corte: ninguém fala, mas o tiroteio come solto.

    Sem isto a tesoura tirava o tiroteio inteiro só porque o streamer ficou quieto. Pausa comprida
    guarda os ``maximo`` segundos com mais ação; silêncio de verdade continua saindo.
    ``inicio`` é o segundo do vídeo em que o mapa começa (o corte usa um pedaço do mapa do vídeo longo).
    """
    if not mapa:
        return []
    ficam = []
    for a, b in ((x["f"], y["i"]) for x, y in zip(palavras, palavras[1:])):
        if b - a < silencio_min:
            continue
        seguidos = []                                    # partes da pausa com ação forte: [ini, fim, soma da ação]
        for k in range(max(0, int(a - inicio)), min(len(mapa), int(b - inicio) + 1)):
            x, y = max(a, k + inicio), min(b, k + 1 + inicio)
            if mapa[k] < ACAO_FORTE or y <= x:
                continue
            if seguidos and x - seguidos[-1][1] < 0.01:
                seguidos[-1][1] = y
                seguidos[-1][2] += mapa[k] * (y - x)
            else:
                seguidos.append([x, y, mapa[k] * (y - x)])
        if not seguidos:
            continue
        x, y, _ = max(seguidos, key=lambda s: s[2])      # um pedaço só por pausa: picotar tiroteio fica feio
        if y - x > maximo:
            def forca(ini):
                return sum(mapa[k] * max(0.0, min(ini + maximo, k + 1 + inicio) - max(ini, k + inicio))
                           for k in range(max(0, int(ini - inicio)), min(len(mapa), int(ini + maximo - inicio) + 2)))
            passos = [x + 0.5 * k for k in range(int((y - x - maximo) / 0.5) + 1)]
            x = max(passos, key=lambda ini: (round(forca(ini), 3), -ini))
            y = x + maximo
        ficam.append((round(x, 3), round(y, 3)))
    return ficam


def _nota(fs, chaves, alvo, editado=None, acao=0.0):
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
    tamanho = 1.0 - min(1.0, abs((editado if editado is not None else dur) - alvo) / alvo)
    palavras_acao = _palavras_de_acao(normais)
    # pedido do dono: os cortes são nas partes de AÇÃO (tiro, luta, carro, fuga, diversão), não na conversa
    nota = (4.0 * acao + 0.45 * min(10, palavras_acao)
            + 0.8 * densidade + 0.4 * cobertura + 0.25 * min(8, fortes) + 0.15 * min(10, assunto)
            + 0.8 * gancho + 0.5 * fecha + 0.8 * tamanho - 0.3 * buracos - 0.15 * min(10, vicios))
    return round(nota, 3), {"acao": round(acao, 2), "palavras_acao": palavras_acao, "densidade": round(densidade, 2),
                            "fortes": fortes, "gancho": round(gancho, 2), "fecha": bool(fecha)}


class Editado:
    """Quanto um trecho do bruto dura depois da edição (sem as pausas, os vícios e com o respiro).

    Faz a mesma conta da tesoura da K.A.R.E.N. (etapa 2): pausa menor que ``silencio_min`` fica,
    pausa maior vira corte seco com um respiro de cada lado. Assim um corte pedido com 60 s
    sai com 60 s, e não com os 30 e poucos que sobravam numa live cheia de pausas.
    ``ficam`` são as pausas com ação que a tesoura deixa (``pausas_com_acao``).
    """

    def __init__(self, palavras, silencio_min=0.35, respiro=0.10, ficam=()):
        def sobra(g):
            return g if g < silencio_min else min(g, 2 * respiro)

        ficam = sorted(ficam)
        k = 0
        self.respiro = respiro
        self.dur = [0.0]
        self.gap = [0.0]
        ant = None
        for w in palavras:
            fala = 0.0 if editor.e_vicio(w["p"]) else max(0.0, w["f"] - w["i"])
            self.dur.append(self.dur[-1] + fala)
            if ant is None:
                self.gap.append(0.0)
            else:
                a, b = ant["f"], max(ant["f"], w["i"])
                while k < len(ficam) and ficam[k][1] <= a:
                    k += 1
                if k < len(ficam) and ficam[k][0] < b:
                    x, y = max(a, ficam[k][0]), min(b, ficam[k][1])
                    self.gap.append(self.gap[-1] + (y - x) + sobra(x - a) + sobra(b - y))
                else:
                    self.gap.append(self.gap[-1] + sobra(b - a))
            ant = w

    def segundos(self, a, b):
        """Duração editada das palavras a..b (índices na transcrição, inclusive)."""
        return (self.dur[b + 1] - self.dur[a]) + (self.gap[b + 1] - self.gap[a + 1]) + 2 * self.respiro


def _por_acao(mapa, n, alvo, total):
    """Sem fala: as N janelas de ``alvo`` segundos com mais ação no som, sem sobrepor."""
    cand = sorted(((acao_media(mapa, i, i + alvo), i) for i in range(0, max(1, int(total - alvo) + 1), 3)), reverse=True)
    out = []
    for nota, i in cand:
        if any(i < e["fim"] + 3 and i + alvo > e["ini"] - 3 for e in out):
            continue
        out.append({"ini": float(i), "fim": round(min(total, i + alvo), 2), "nota": round(nota * 4, 3),
                    "titulo": f"Ação {len(out) + 1}", "texto": "", "motivos": {"acao": round(nota, 2)}})
        if len(out) == n:
            break
    return sorted(out, key=lambda e: e["ini"])


def escolher(palavras, n, alvo, total, silencio_min=0.35, respiro=0.10, acao=None, janelas=None):
    """As N melhores janelas, sem sobrepor, que duram cerca de ``alvo`` segundos DEPOIS da edição.

    ``acao`` é o mapa de ação por segundo (``mapa_de_acao``): pesa mais que tudo na nota.
    ``janelas`` são as partes do vídeo que foram ouvidas: um corte nunca pula de uma para outra.
    Devolve [{ini, fim, nota, titulo, texto, motivos}] na ordem do vídeo.
    Sem palavras, usa só o som (as partes com mais ação); sem nada, divide em partes iguais.
    """
    n = max(1, int(n))
    alvo = float(alvo)
    fr = texto.frases(palavras)
    if not fr and acao:
        return _por_acao(acao, n, alvo, total)
    if not fr:
        passo = total / n
        return [{"ini": round(k * passo, 2), "fim": round(min(total, k * passo + alvo), 2), "nota": 0.0,
                 "titulo": f"Parte {k + 1}", "texto": "", "motivos": {}} for k in range(n)]
    chaves = {_norm(c) for c in texto.palavras_chave([f["texto"] for f in fr], 12)}
    ed = Editado(palavras, silencio_min, respiro, pausas_com_acao(palavras, acao, silencio_min))

    def editado(i, j):
        return ed.segundos(fr[i]["palavras"][0]["idx"], fr[j]["palavras"][-1]["idx"])

    def parte(f):
        return next((k for k, (a, b) in enumerate(janelas or []) if a - 1 <= f["i"] <= b + 1), 0)

    partes = [parte(f) for f in fr]
    ultima = [len(fr) - 1] * len(fr)                          # última frase da mesma parte
    for k in range(len(fr) - 2, -1, -1):
        ultima[k] = ultima[k + 1] if partes[k] == partes[k + 1] else k
    total_editado = editado(0, len(fr) - 1)
    candidatos = []
    for i in range(len(fr)):
        j = i
        while j < ultima[i] and editado(i, j) < alvo * 0.97:   # cresce até o tempo pedido, já editado
            j += 1
        if editado(i, j) < min(alvo * 0.9, total_editado * 0.9):
            continue                                        # perto do fim não sobra fala: corte curto não serve
        if editado(i, j) > alvo * 1.25:                     # uma frase longa demais: pula este começo
            continue
        fs = fr[i:j + 1]
        nota, motivos = _nota(fs, chaves, alvo, editado(i, j), acao_media(acao, fs[0]["i"], fs[-1]["f"]))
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

    if p.get("releitura", True) and transcricao.baixar_por_tras():
        ctx.log("Baixando por trás o modelo que deixa a legenda mais certa (~1,6 GB, só uma vez). Os cortes não esperam por ele.",
                agente=AGENTE)

    # 1. ouvir o vídeo inteiro uma vez
    palavras, acao, janelas = [], [], None
    ritmo = (float(p.get("silencio_min", 0.35)), float(p.get("respiro", 0.10)))
    srt = next((entrada.with_suffix(s) for s in (".srt", ".vtt") if entrada.with_suffix(s).exists()), None)
    ctx.cartao(AGENTE, "transcricao", "Ouvindo o vídeo longo")
    wav = ctx.caminho("audio16k_longo.wav")
    if info["tem_audio"]:
        ffmpeg.extrair_som(entrada, wav, 16000, 1)
        ctx.tarefa(AGENTE, "Procurando as partes de ação (tiro, luta, carro, fuga)")
        acao = mapa_de_acao(wav)
        if acao:
            forte = sum(1 for v in acao if v >= 0.6)
            ctx.log(f"Mapa de ação: {forte} s de ação forte em {len(acao)} s de vídeo. Os cortes vão para essas partes.",
                    "ok", AGENTE)
    if srt:
        palavras = s1_audio._srt(srt)
        ctx.log(f"Usando a legenda {srt.name}.", agente=AGENTE)
    elif info["tem_audio"]:
        try:
            for folga in (5.0, 15.0, 1e9):                   # ouve onde tem ação; se não render todos, ouve mais
                janelas = transcricao.janelas_para_ouvir(acao, n, alvo, info["duracao"], folga)
                ouvir_s = sum(b - a for a, b in janelas)
                if ouvir_s < info["duracao"] * 0.95:
                    ctx.log(f"Vou ouvir só as partes com mais ação: {_mmss(ouvir_s)} de {_mmss(info['duracao'])}.", "ok", AGENTE)
                palavras, idioma = s1_audio._whisper(ctx, wav, p.get("idioma"), entrada, janelas, agente=AGENTE)
                p["idioma"] = idioma or p.get("idioma")
                if ouvir_s >= info["duracao"] * 0.95 or len(escolher(palavras, n, alvo, info["duracao"], *ritmo, acao, janelas)) >= n:
                    break
        except ImportError:
            ctx.log("Sem o faster-whisper, a A.I.D.A. não consegue ouvir as falas: vou dividir o vídeo em partes iguais.",
                    "aviso", AGENTE)
    ctx.cartao(AGENTE, "transcricao", "Ouvindo o vídeo longo", estado="fechar")
    ctx.checar()

    # 2. escolher os momentos
    ctx.tarefa(AGENTE, "Escolhendo os melhores momentos")
    escolhidos = escolher(palavras, n, alvo, info["duracao"], *ritmo, acao, janelas)
    if len(escolhidos) < n:
        ctx.log(f"O vídeo só rende {len(escolhidos)} corte(s) de ~{alvo:.0f} s sem repetir trecho.", "aviso", AGENTE)
    ctx.cartao(AGENTE, "cortes", "Melhores momentos")
    pasta = ctx.caminho("cortes", "x").parent
    for velho in pasta.glob("corte_*.mp4"):               # versões antigas guardavam uma cópia pesada de cada corte
        velho.unlink(missing_ok=True)
    planos = []
    for k, e in enumerate(escolhidos, 1):
        ctx.checar()
        ini = max(0.0, e["ini"] - FOLGA)
        fim = min(info["duracao"], e["fim"] + FOLGA)
        ctx.tarefa(AGENTE, f"Separando o corte {k} ({_mmss(ini)}–{_mmss(fim)})")
        trecho = [{"p": w["p"], "i": round(w["i"] - ini, 3), "f": round(w["f"] - ini, 3)}
                  for w in palavras if w["i"] >= ini - 0.01 and w["f"] <= fim + 0.01]
        falas = pasta / f"corte_{k}.json"
        timeline.salvar_json(falas, {"palavras": trecho, "idioma": p.get("idioma") or "pt",
                                           "origem": f"transcrição do vídeo longo ({_mmss(ini)}–{_mmss(fim)})"})
        thumb = pasta / f"corte_{k}.jpg"
        ffmpeg.extrair_quadro(entrada, ini + min(1.5, (fim - ini) / 3), thumb, 360, exato=False)
        plano = {"n": k, "ini": round(ini, 2), "fim": round(fim, 2), "titulo": e["titulo"], "nota": e["nota"],
                 "texto": e["texto"], "motivos": e["motivos"], "thumb": ctx.url(thumb),
                 "arquivo": str(entrada), "trecho": [round(ini, 3), round(fim, 3)], "transcricao": str(falas),
                 "acao": acao[int(ini):int(fim) + 2], "acao_inicio": round(int(ini) - ini, 3)}
        planos.append(plano)
        ctx.item(AGENTE, "cortes", id=f"corte{k}", label=f"Corte {k} · {e['titulo']}", thumb=plano["thumb"],
                 detalhe=f"{_mmss(ini)}–{_mmss(fim)} · nota {e['nota']:.1f}")
    ctx.ev("cortes_plano", AGENTE, cortes=[{x: pl[x] for x in ("n", "ini", "fim", "titulo", "nota", "texto", "thumb")}
                                           for pl in planos])
    ctx.cartao(AGENTE, "cortes", "Melhores momentos", estado="fechar")
    ctx.tarefa(AGENTE, f"{len(planos)} cortes prontos para editar", estado="livre")
    return planos


def sub_projeto(projeto, plano, pasta_saida=None):
    """O projeto de um corte: mesmo estilo e áudio, com o próprio vídeo e a própria transcrição."""
    sub = {**projeto, "estilo": dict(projeto.get("estilo", {})), "audio": dict(projeto.get("audio", {}))}
    sub["nome"] = f"{projeto['nome']} · corte {plano['n']}"
    sub["entrada"] = plano["arquivo"]
    sub["trecho"] = plano.get("trecho")                              # onde o corte começa e termina no original
    sub["transcricao"] = plano["transcricao"]
    sub["n_corte"] = plano["n"]                                      # cortes do mesmo vídeo ganham ganchos diferentes
    sub["pasta_saida"] = pasta_saida or projeto.get("pasta_saida")   # os cortes da rodada ficam juntos
    sub["acao"] = {"mapa": plano.get("acao") or [], "inicio": plano.get("acao_inicio", 0.0)}
    sub["cortes"] = {"quantidade": 1, "duracao": projeto.get("cortes", {}).get("duracao", 45)}
    sub["duracao_alvo"] = None
    sub.pop("demo", None)
    return sub

