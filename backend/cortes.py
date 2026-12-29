"""Modo cortes · A.I.D.A. · Um vídeo longo vira N vídeos curtos.

A.I.D.A. ouve o vídeo inteiro uma vez (Whisper, ou a legenda .srt ao lado),
dá nota a cada trecho possível do tamanho pedido e fica com os N melhores,
sem sobrepor. Cada trecho guarda onde começa e termina no arquivo original, com a sua
parte da transcrição, e passa pelo pipeline inteiro como um vídeo próprio: os agentes
editam um corte de cada vez, na frente do dono. Nada é recortado antes: o render lê
direto do original, uma codificação só.

A nota é local (sem chave de API). Pesam o mesmo tanto (pedido do dono) a AÇÃO, no som do jogo (tiro,
explosão, motor, briga) e na fala, e a REAÇÃO de quem joga: risada, susto, grito, espanto (``reacao.py``).
Barulho sem ninguém reagindo não ganha sozinho de uma cena engraçada e calma. Depois vêm um começo que já
abre no momento forte, um final que espera o desfecho e a fala corrida. Os pesos mudam um pouco com o que
o dono aprova na Biblioteca (``gosto.py``).
"""
import re

from . import config, editor, ffmpeg, gosto, reacao, texto, timeline, transcricao
from .pipeline import s1_audio

AGENTE = "aida"

# Palavras de ação na fala (sem acento). Sempre a palavra inteira: "corre" contava em "correto", "moto" em
# "motorista" e "arma" em "armário".
ACAO = re.compile(
    r"tiros?|tiroteio|atir(a|ar|ei|ou|ando|aram|em)|balas?|armas?|armad[oa]s?|fuzil|fuzis|pistolas?|escopeta|sniper|headshot|"
    r"mat(a|ar|ei|ou|aram|ando)|morr(e|er|i|eu|eram|endo)|explo(de|diu|dir|dindo|di|sao|soes)|bombas?|granadas?|"
    r"corr(e|er|i|eu|endo|am)|fug(a|i|ir|iu|indo)|fog(e|em)|policia|policial|policiais|viaturas?|perseguicao|perseguindo|"
    r"carros?|motos?|aviao|avioes|helicopteros?|aceler(a|ar|ou|ando)|bat(eu|er|i|ida|idas|endo)|capot(ou|ei|ar|ando)|"
    r"lut(a|ar|ou|ando)|brig(a|ar|ou|ando)|socos?|porradas?|kills?|abates?|derrub(ei|ou|a|ar|ando)|"
    r"assalt(o|ar|ou|ando|os)|roub(o|ar|ou|ei|ando|os)|bancos?|cuidado")
FOLGA = 0.15          # segundos mantidos antes da primeira palavra e depois da última


def _norm(p):
    return texto.normalizar(texto.limpar_palavra(p))


def _palavras_de_acao(normais):
    return sum(1 for p in normais if p and ACAO.fullmatch(p))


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


# Quanto vale cada pista na nota. Todas vão de 0 a 1, menos as que tiram ponto. ``gosto.py`` mexe um pouco nestes pesos.
PESOS = {"acao": 3.0, "reacao": 3.0, "palavras_acao": 2.0, "palavras_reacao": 3.0, "abertura": 1.0, "gancho": 0.8, "fecho": 1.0,
         "densidade": 0.8, "cobertura": 0.4, "fortes": 0.8, "assunto": 0.6, "tamanho": 0.8, "buracos": -0.3, "vicios": -1.5}
EM_PALAVRAS = (("reação", ("reacao", "palavras_reacao")), ("ação", ("acao", "palavras_acao")),
               ("começo forte", ("abertura", "gancho")), ("final fechado", ("fecho",)))


def interesse(acao, reac):
    """O que há de mais forte em cada segundo: a ação do jogo ou a reação de quem joga."""
    if not reac or not acao:
        return list(acao or reac or [])
    n = max(len(acao), len(reac))
    a, b = list(acao) + [0.0] * (n - len(acao)), list(reac) + [0.0] * (n - len(reac))
    return [max(x, y) for x, y in zip(a, b)]


def _auge(mapa, ini, fim, parte=0.25):
    """A média dos segundos mais fortes do trecho: a reação é um pico de poucos segundos, e a média de tudo esconderia ela."""
    vs = sorted(mapa[max(0, int(ini)):int(fim) + 1], reverse=True) if mapa else []
    vs = vs[:max(1, int(len(vs) * parte))]
    return sum(vs) / len(vs) if vs else 0.0


def _reacao_do_trecho(reac, ini, fim):
    """O pico manda, mas o corte que ri do começo ao fim vale mais do que o que só pega o finzinho da risada."""
    return 0.6 * _auge(reac, ini, fim) + 0.4 * acao_media(reac, ini, fim)


def _gancho(frase):
    g = 0.0
    if "?" in frase:
        g += 0.5
    if any(c.isdigit() for c in frase):
        g += 0.25
    if any(_norm(p) in ("voce", "voces", "seu", "sua") for p in frase.split()):
        g += 0.25
    if texto.comeca_com_marcador(frase):             # "então…", "mas…" no começo pede contexto
        g -= 0.3
    if editor.e_saudacao(frase):                     # editor não abre um corte com "e aí pessoal"
        g -= 0.8
    return g


QUENTE = 0.6                # a partir daqui a cena ainda está acontecendo: não é hora de acabar


def _fecho(f, prox, forte):
    """Quanto a frase ``f`` serve de final, de -1 a 1: fecha a ideia, vem uma pausa e a cena já acabou."""
    dita = f["texto"].rstrip()
    if re.search(r"[.!…]$", dita):
        nota = 0.4
    elif dita.endswith("?"):
        nota = 0.0                                   # pergunta sem resposta não fecha
    else:
        nota = -0.8                                  # vírgula ou nada: a frase continua, mesmo que venha uma pausa
    pausa = prox["i"] - f["f"] if prox else 3.0
    nota += 0.3 * min(1.0, max(0.0, pausa) / 1.2)
    if reacao.contar([_norm(p) for p in f["texto"].split()]):
        nota += 0.3                                  # termina na reação ("bizarro, velho"): é o desfecho
    if forte and _auge(forte, f["f"] + 1, f["f"] + 4, 1.0) >= QUENTE:
        nota -= 0.9                                  # logo depois ainda tem tiroteio ou grito: cortaria no meio
    return nota


CAUDA_MAX = 2.0


def _cauda(fim, prox_ini, forte, total):
    """Segundos que ficam depois da última palavra: a risada ou a explosão que ainda está acontecendo."""
    limite = min(CAUDA_MAX, total - fim, prox_ini - fim - 0.15)
    t = 0.0
    while t + 0.25 <= limite and int(fim + t) < len(forte or []) and forte[int(fim + t)] >= 0.5:
        t += 0.25
    return round(t, 2)


def _nota(fs, chaves, alvo, editado=None, acao=0.0, reac=0.0, abertura=0.0, fecho=None, gostos=None):
    """Nota de uma janela (lista de frases). Quanto maior, melhor o corte."""
    ws = [w for f in fs for w in f["palavras"]]
    dur = fs[-1]["f"] - fs[0]["i"]
    if dur <= 0 or not ws:
        return 0.0, {}
    normais = [_norm(w["p"]) for w in ws]
    v = {"acao": acao, "reacao": reac, "abertura": abertura,
         "palavras_acao": min(8, _palavras_de_acao(normais)) / 8,
         "palavras_reacao": min(1.0, reacao.contar(normais) / max(3.0, dur / 4)),   # uma a cada 4 s já é o máximo
         "gancho": _gancho(fs[0]["texto"]),
         "fecho": _fecho(fs[-1], None, None) if fecho is None else fecho,
         "densidade": min(1.0, (len(ws) / dur) / 3.0),                     # ~3 palavras/s = fala corrida
         "cobertura": min(1.0, sum(w["f"] - w["i"] for w in ws) / dur),
         "fortes": min(8, sum(1 for p in normais if p in texto.FORTES or p in texto.NEGATIVAS)) / 8,
         "assunto": min(10, sum(1 for p in normais if p in chaves)) / 10,
         "tamanho": 1.0 - min(1.0, abs((editado if editado is not None else dur) - alvo) / alvo),
         "buracos": sum(max(0.0, b["i"] - a["f"] - 1.2) for a, b in zip(ws, ws[1:])),
         "vicios": min(10, sum(1 for w in ws if editor.e_vicio(w["p"]))) / 10}
    nota = sum(PESOS[k] * (gostos or {}).get(k, 1.0) * x for k, x in v.items())
    return round(nota, 3), {k: round(float(x), 3) for k, x in v.items()}


def por_que(motivos):
    """As duas razões que mais pesaram na escolha, em português: "reação e começo forte"."""
    pontos = [(sum(PESOS[c] * motivos.get(c, 0.0) for c in campos), nome) for nome, campos in EM_PALAVRAS]
    fortes = [nome for p, nome in sorted(pontos, key=lambda x: -x[0]) if p >= 0.5][:2]
    return " e ".join(fortes) or "fala corrida"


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
        out.append({"ini": float(i), "fim": round(min(total, i + alvo), 2), "cauda": 0.0, "nota": round(nota * 4, 3),
                    "titulo": f"Ação {len(out) + 1}", "texto": "", "motivos": {"acao": round(nota, 2)}})
        if len(out) == n:
            break
    return sorted(out, key=lambda e: e["ini"])


def escolher(palavras, n, alvo, total, silencio_min=0.35, respiro=0.10, acao=None, janelas=None, reac=None, gostos=None):
    """As N melhores janelas, sem sobrepor, que duram cerca de ``alvo`` segundos DEPOIS da edição.

    ``acao`` e ``reac`` são os mapas por segundo (``mapa_de_acao`` e ``reacao.mapa_de_reacao``).
    ``janelas`` são as partes do vídeo que foram ouvidas: um corte nunca pula de uma para outra.
    ``gostos`` são os ajustes de peso aprendidos com a Biblioteca (``gosto.aprender``).
    O corte pode ter de 93% a 115% do tempo pedido: dentro disso, acaba na frase que melhor fecha a cena.
    Devolve [{ini, fim, cauda, nota, titulo, texto, motivos}] na ordem do vídeo.
    Sem palavras, usa só o som (as partes mais fortes); sem nada, divide em partes iguais.
    """
    n = max(1, int(n))
    alvo = float(alvo)
    fr = texto.frases(palavras)
    forte = interesse(acao, reac)
    if not fr and forte:
        return _por_acao(forte, n, alvo, total)
    if not fr:
        passo = total / n
        return [{"ini": round(k * passo, 2), "fim": round(min(total, k * passo + alvo), 2), "cauda": 0.0, "nota": 0.0,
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
    fechos = [_fecho(f, fr[k + 1] if k < ultima[k] else None, forte) for k, f in enumerate(fr)]
    minimo = min(alvo * 0.93, editado(0, len(fr) - 1) * 0.9)
    maximo = min(alvo * 1.15, max(alvo * 1.02, editor.DURACAO_MAXIMA))
    candidatos = []
    for i in range(len(fr)):
        finais, j = [], i
        while j <= ultima[i]:
            d = editado(i, j)
            if d >= minimo and (d <= maximo or (not finais and d <= alvo * 1.25)):
                finais.append((PESOS["fecho"] * fechos[j] - PESOS["tamanho"] * abs(d - alvo) / alvo, j))
            if d > maximo:
                break
            j += 1
        if not finais:
            continue                        # perto do fim não sobra fala, ou uma frase longa demais: pula este começo
        j = max(finais, key=lambda x: (x[0], -x[1]))[1]
        fs = fr[i:j + 1]
        ini, fim = fs[0]["i"], fs[-1]["f"]
        nota, motivos = _nota(fs, chaves, alvo, editado(i, j), acao_media(acao, ini, fim), _reacao_do_trecho(reac, ini, fim),
                              _auge(forte, ini, ini + 4, 0.5), fechos[j], gostos)
        candidatos.append((nota, fs, motivos, _cauda(fim, fr[j + 1]["i"] if j + 1 < len(fr) else total, forte, total)))
    candidatos.sort(key=lambda c: -c[0])
    escolhidos = []
    for nota, fs, motivos, cauda in candidatos:
        ini, fim = fs[0]["i"], fs[-1]["f"]
        if any(ini < e["fim"] + 3 and fim > e["ini"] - 3 for e in escolhidos):
            continue
        textos = [f["texto"] for f in fs]
        kw = texto.palavras_chave(textos, 2)
        titulo = " · ".join(k.capitalize() for k in kw) if kw else f"Trecho {len(escolhidos) + 1}"
        escolhidos.append({"ini": round(ini, 3), "fim": round(fim, 3), "cauda": cauda, "nota": nota, "titulo": titulo,
                           "texto": " ".join(textos)[:160], "motivos": motivos})
        if len(escolhidos) == n:
            break
    return sorted(escolhidos, key=lambda e: e["ini"])


def buracos_com_reacao(palavras, reac, janelas, minimo=2.5, maximo=12):
    """[(ini, fim)] onde a voz reage mas a transcrição ficou muda: justo no grito e na risada o Whisper pula a fala."""
    marcas = [(a, a) for a, _ in janelas] + [(w["i"], w["f"]) for w in palavras] + [(b, b) for _, b in janelas]
    marcas.sort()
    achados, ate = [], None
    for i, f in marcas:
        if ate is not None and i - ate >= minimo and any(a - 0.1 <= ate and i <= b + 0.1 for a, b in janelas):
            vs = (reac or [])[int(ate):int(i) + 1]
            if vs and max(vs) >= 0.5:
                pico = int(ate) + vs.index(max(vs))
                achados.append((max(vs), max(ate, pico - 15.0), min(i, pico + 15.0)))
        ate = f if ate is None else max(ate, f)
    achados.sort(key=lambda x: -x[0])
    return sorted((round(a, 2), round(b, 2)) for _, a, b in achados[:maximo])


def _completar(ctx, wav, palavras, reac, janelas):
    """Ouve de novo, um por um, os buracos com reação e põe no lugar as falas que faltavam."""
    buracos = buracos_com_reacao(palavras, reac, janelas)
    if not buracos:
        return palavras
    ctx.tarefa(AGENTE, "Ouvindo de novo as reações que ficaram sem texto")
    p = ctx.projeto
    nome = p.get("whisper_modelo") or config.env("WHISPER_MODEL", "small")
    achadas = []
    for a, b in buracos:
        novas, _, _ = transcricao.ouvir_janelas(wav, [(max(0.0, a - 0.3), b + 0.3)], p.get("idioma"), nome, checar=ctx.checar)
        achadas += [w for w in novas if a - 0.05 <= w["i"] and w["f"] <= b + 0.05]
    if achadas:
        ctx.log(f"{len(achadas)} palavras recuperadas nas reações que a primeira transcrição tinha pulado.", "ok", AGENTE)
    return sorted(palavras + achadas, key=lambda w: w["i"])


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
    palavras, acao, reac, janelas = [], [], [], None
    gostos, licao = gosto.aprender()
    if licao:
        ctx.log(licao, "ok", AGENTE)
    ritmo = (float(p.get("silencio_min", 0.35)), float(p.get("respiro", 0.10)))
    srt = next((entrada.with_suffix(s) for s in (".srt", ".vtt") if entrada.with_suffix(s).exists()), None)
    ctx.cartao(AGENTE, "transcricao", "Ouvindo o vídeo longo")
    wav = ctx.caminho("audio16k_longo.wav")
    if info["tem_audio"]:
        ffmpeg.extrair_som(entrada, wav, 16000, 1)
        ctx.tarefa(AGENTE, "Procurando a ação do jogo e as reações (risada, susto, grito)")
        acao = mapa_de_acao(wav)
        if acao:
            forte = sum(1 for v in acao if v >= 0.6)
            ctx.log(f"Mapa de ação: {forte} s de ação forte em {len(acao)} s de vídeo.", "ok", AGENTE)
        reac = reacao.mapa_de_reacao(wav)
        if any(v >= 0.6 for v in reac):
            ctx.log(f"Reações: a voz sai do normal em {sum(1 for v in reac if v >= 0.6)} s do vídeo (risada, susto, grito).",
                    "ok", AGENTE)
    if srt:
        palavras = s1_audio._srt(srt)
        ctx.log(f"Usando a legenda {srt.name}.", agente=AGENTE)
    elif info["tem_audio"]:
        try:
            for folga in (5.0, 15.0, 1e9):                   # ouve onde tem ação ou reação; se não render todos, ouve mais
                janelas = transcricao.janelas_para_ouvir(acao, n, alvo, info["duracao"], folga, reac)
                ouvir_s = sum(b - a for a, b in janelas)
                if ouvir_s < info["duracao"] * 0.95:
                    ctx.log(f"Vou ouvir só as partes com mais ação ou reação: {_mmss(ouvir_s)} de {_mmss(info['duracao'])}.", "ok", AGENTE)
                palavras, idioma = s1_audio._whisper(ctx, wav, p.get("idioma"), entrada, janelas, agente=AGENTE)
                p["idioma"] = idioma or p.get("idioma")
                palavras = _completar(ctx, wav, palavras, reac, janelas)
                if ouvir_s >= info["duracao"] * 0.95 or len(escolher(palavras, n, alvo, info["duracao"], *ritmo, acao, janelas, reac, gostos)) >= n:
                    break
        except ImportError:
            ctx.log("Sem o faster-whisper, a A.I.D.A. não consegue ouvir as falas: vou dividir o vídeo em partes iguais.",
                    "aviso", AGENTE)
    ctx.cartao(AGENTE, "transcricao", "Ouvindo o vídeo longo", estado="fechar")
    ctx.checar()

    # 2. escolher os momentos
    ctx.tarefa(AGENTE, "Escolhendo os melhores momentos")
    escolhidos = escolher(palavras, n, alvo, info["duracao"], *ritmo, acao, janelas, reac, gostos)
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
        fim = min(info["duracao"], e["fim"] + e["cauda"] + FOLGA)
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
                 "cauda": e["cauda"],
                 "acao": acao[int(ini):int(fim) + 2], "acao_inicio": round(int(ini) - ini, 3)}
        planos.append(plano)
        ctx.item(AGENTE, "cortes", id=f"corte{k}", label=f"Corte {k} · {e['titulo']}", thumb=plano["thumb"],
                 detalhe=f"{_mmss(ini)}–{_mmss(fim)} · nota {e['nota']:.1f}" + (f" · {por_que(e['motivos'])}" if e["motivos"] else ""))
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
    sub["cauda"] = plano.get("cauda") or 0.0                         # a risada ou a explosão depois da última palavra
    sub["motivos"] = plano.get("motivos") or {}                      # por que foi escolhido: a Biblioteca aprende com isto
    sub["cortes"] = {"quantidade": 1, "duracao": projeto.get("cortes", {}).get("duracao", 45)}
    sub["duracao_alvo"] = None
    sub.pop("demo", None)
    return sub

