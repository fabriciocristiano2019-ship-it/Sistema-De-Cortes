"""A sonoplastia dos cortes · VERONICA: que efeito entra, em que instante e em que volume.

Três partes:

* ``SONS``      os efeitos (impacto, passada, subida, estalo). São feitos uma vez em
                sintese.py e ficam guardados em data/_sons.
* ``planejar``  escolhe onde cada efeito cai. O som acompanha o que o olho vê: impacto na
                abertura e nas pancadas do jogo, passada nos zooms, estalo na palavra forte
                da legenda. O auge do som cai no quadro exato da mudança.
* ``montar``    a mesa de som: tira as pausas, põe o bip nos palavrões, abaixa o jogo na hora
                do efeito, junta a trilha e entrega o áudio pronto no volume das redes.

O volume de cada efeito acompanha o som do jogo naquele instante, medido só na faixa que o
alto-falante do celular reproduz (é no celular que as pessoas assistem). Assim o efeito
aparece no meio do tiroteio e não assusta na parte calma.
"""
import math
import wave
from functools import lru_cache

import numpy as np

from . import config, sintese, texto, timeline

SR = sintese.SR
VERSAO = 1                       # muda quando a receita dos sons muda: os guardados são refeitos
CELULAR = 250                    # Hz: abaixo disto o alto-falante do celular quase não toca

SONS = {
    "impacto-1": ("Impacto", lambda: sintese.impacto(0)),
    "impacto-2": ("Impacto seco", lambda: sintese.impacto(1)),
    "passada-1": ("Passada", lambda: sintese.passada(0)),
    "passada-2": ("Passada rápida", lambda: sintese.passada(1)),
    "passada-3": ("Passada longa", lambda: sintese.passada(2)),
    "subida-1": ("Subida de tensão", lambda: sintese.subida(1.0)),
    "estalo-1": ("Estalo", lambda: sintese.estalo(0)),
    "estalo-2": ("Estalo médio", lambda: sintese.estalo(1)),
    "estalo-3": ("Estalo agudo", lambda: sintese.estalo(2)),
}

# Força dos efeitos (Configurações > Áudio).
# cada: segundos entre um efeito e outro · minimo: nunca mais perto que isto · margem: dB acima do
# som do jogo (margem_fala: quando alguém está falando) · abaixa: quanto o jogo recua na batida ·
# piso: no silêncio, o efeito toca nesse nível em relação ao volume médio do corte
FORCAS = {
    "fortes": {"nome": "Fortes", "cada": 3.4, "minimo": 2.2, "margem": 3.0, "margem_fala": 2.0, "abaixa": 7.0, "piso": 0.0},
    "medios": {"nome": "Médios", "cada": 6.0, "minimo": 3.5, "margem": 0.0, "margem_fala": -1.5, "abaixa": 4.5, "piso": -5.0},
    "leves": {"nome": "Leves", "cada": 9.0, "minimo": 5.0, "margem": -4.0, "margem_fala": -5.0, "abaixa": 2.0, "piso": -10.0},
    "desligado": {"nome": "Desligado"},
}
SUBIDA_ABAIXO = 1.5              # a subida é longa: fica um pouco abaixo dos outros
# Como o jogo recua em cada tipo de efeito: (começa a descer, chega embaixo, fica até, voltou) em
# segundos a partir do auge do efeito, e que parte do recuo da força ele usa
RECUOS = {
    "impacto": ((-0.03, -0.005, 0.20, 0.42), 1.0),
    "passada": ((-0.14, -0.04, 0.05, 0.18), 0.8),
    "estalo": ((-0.02, -0.004, 0.06, 0.14), 0.7),
    "subida": ((-0.90, -0.05, 0.02, 0.06), 0.5),
}


def forca_de(audio):
    f = str((audio or {}).get("efeitos_forca") or "fortes")
    return f if f in FORCAS else "fortes"


# --------------------------------------------------------------------------- #
# Os sons, guardados em data/_sons
# --------------------------------------------------------------------------- #
def pasta_dos_sons():
    return config.DATA / "_sons" / f"v{VERSAO}"


def arquivo(nome):
    """O .wav do efeito (criado na primeira vez, depois só reaproveitado)."""
    destino = pasta_dos_sons() / f"{nome}.wav"
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        novo = destino.with_suffix(".parcial")
        sintese.salvar_wav(novo, SONS[nome][1]())
        novo.replace(destino)
    return destino


def _so_celular(x, sr):
    """O som como o alto-falante do celular toca: sem os graves."""
    if x.size < 8:
        return x
    f = np.fft.rfftfreq(x.size, 1 / sr)
    return np.fft.irfft(np.fft.rfft(x) / np.sqrt(1 + (CELULAR / np.maximum(f, 1e-3)) ** 8), x.size).astype(np.float32)


def _db(energia):
    return 10 * math.log10(max(float(energia), 1e-12))


@lru_cache(maxsize=None)
def som(nome):
    """(amostras estéreo, segundo do auge, volume no auge em dB) de um efeito."""
    x = SONS[nome][1]()
    c = _so_celular(x.mean(axis=1), SR)
    soma = np.concatenate([[0.0], np.cumsum(c.astype(np.float64) ** 2)])
    curto, n = int(0.005 * SR), min(c.size, int(0.1 * SR))
    auge = (int((soma[curto:] - soma[:-curto]).argmax()) + curto / 2) / SR
    return x, auge, _db((soma[n:] - soma[:-n]).max() / n)


def nivel(x, sr, a, b):
    """Volume (dB) entre os segundos ``a`` e ``b``, como se ouve no celular."""
    folga = 0.05
    i, j = max(0, int((a - folga) * sr)), min(len(x), int((b + folga) * sr))
    trecho = np.asarray(x[i:j], dtype=np.float32)
    if trecho.ndim > 1:
        trecho = trecho.mean(axis=1)
    if trecho.size < 16:
        return -90.0
    c = _so_celular(trecho, sr)
    k0, k1 = max(0, int(a * sr) - i), max(1, int(b * sr) - i)
    miolo = c[k0:k1]
    return _db(np.mean(miolo.astype(np.float64) ** 2)) if miolo.size else -90.0


# --------------------------------------------------------------------------- #
# Onde cada efeito cai
# --------------------------------------------------------------------------- #
def sem_pausas(sinal, sr, regioes):
    """O som do bruto só com os trechos que ficaram, isto é, no tempo do vídeo final."""
    partes = [sinal[int(round(a * sr)):int(round(b * sr))] for a, b in regioes]
    return np.concatenate(partes) if partes else sinal[:0]


def batidas(sinal, sr, quantas, distancia=7.0, desde=3.5, ate=None, falas=()):
    """As pancadas mais fortes do jogo (explosão, batida, rajada): [segundo, ...], da maior para a menor.

    Procura onde o som pula de repente, nos graves (explosão) e no resto (tiro, batida), e dá nota
    pelo tamanho do pulo e por quanto aquele instante é alto dentro do próprio corte. ``falas`` são
    os trechos falados: ali o pulo costuma ser só a pessoa começando a falar, então vale menos.
    """
    q, passo = 512, max(1, sr // 100)
    n = (sinal.size - q) // passo
    if n < 60 or quantas < 1:
        return []
    f = np.fft.rfftfreq(q, 1 / sr)
    graves, resto = (f >= 25) & (f <= 95), f > 140
    jan = np.hanning(q).astype(np.float32)
    db = np.zeros((n, 2))
    for k in range(0, n, 2000):
        idx = np.arange(k, min(n, k + 2000))[:, None] * passo + np.arange(q)
        x = np.abs(np.fft.rfft(sinal[idx] * jan, axis=1)) ** 2
        db[k:k + x.shape[0], 0] = x[:, graves].sum(axis=1)
        db[k:k + x.shape[0], 1] = x[:, resto].sum(axis=1)
    db = 10 * np.log10(db + 1e-7)
    soma = np.vstack([np.zeros((1, 2)), np.cumsum(db, axis=0)])

    def media(ini, fim):
        i, j = np.clip(np.arange(n) + ini, 0, n), np.clip(np.arange(n) + fim, 0, n)
        return (soma[j] - soma[i]) / np.maximum(1, j - i)[:, None]

    depois, antes = media(0, 6), media(-22, -2)
    meio, topo = np.percentile(depois, 50, axis=0), np.percentile(depois, 98, axis=0)
    alto = np.clip((depois - meio) / np.maximum(3.0, topo - meio), 0, 1.2)
    nota = (np.clip(depois - antes, 0, 30) / 12 * alto) @ np.array([1.0, 0.55])
    for a, b in falas:
        nota[max(0, int((a - 0.12) * sr / passo)):max(0, int(b * sr / passo))] *= 0.6
    ate = sinal.size / sr - 0.8 if ate is None else ate
    achadas = []
    for k in np.argsort(-nota):
        t = (k * passo + q / 2) / sr
        if nota[k] < 0.35 or len(achadas) >= quantas:
            break
        if t < desde or t > ate or any(abs(t - x) < distancia for x in achadas):
            continue
        i = max(0, int((t - 0.03) * sr))                       # o instante exato: onde o som estoura
        perto = np.abs(sinal[i:i + int(0.12 * sr)])
        t = (i + int(np.argmax(perto >= perto.max() * 0.7))) / sr
        achadas.append(round(t, 3))
    return achadas


def _palavra_forte(p):
    from . import cortes, reacao                                # aqui para não fechar um círculo de importação
    n = texto.normalizar(texto.limpar_palavra(p))
    return bool(n) and (n in texto.FORTES or n in texto.NEGATIVAS or bool(cortes.ACAO.fullmatch(n)) or reacao.contar([n]) > 0)


def _palavras(tl):
    return [w for c in timeline.faixa(tl, "legendas")["clipes"] for w in c.get("palavras") or []]


def planejar(tl, sinal, sr, forca="fortes"):
    """Os blocos de efeito do corte, no tempo do vídeo final (sem id ainda).

    ``sinal`` é o som do corte já sem as pausas (``sem_pausas``).
    """
    cfg = FORCAS.get(forca) or FORCAS["fortes"]
    dur = float(tl["projeto"]["duracao"])
    if "cada" not in cfg or dur < 2.0:
        return []
    fx = timeline.faixa(tl, "destaques")["clipes"]
    maximo = max(2, int(dur / cfg["cada"]))                     # sem contar as subidas
    ocupado, plano, subidas = [], [], []                        # janelas já usadas, [(instante, som, motivo)]
    vez = {"impacto": 0, "passada": 0, "estalo": 0}
    variantes = {"impacto": 2, "passada": 3, "estalo": 3}

    def cabe(t, folga=cfg["minimo"]):
        return 0.25 <= t <= dur - 0.35 and all(t <= a - folga or t >= b + folga for a, b in ocupado)

    def por(t, familia, motivo):
        vez[familia] += 1
        plano.append((t, f"{familia}-{(vez[familia] - 1) % variantes[familia] + 1}", motivo))
        ocupado.append((t, t))

    por(0.0, "impacto", "abertura")
    # o auge da ação: a tensão sobe um segundo e o impacto cai junto com a pancada do jogo
    quantas = max(1, round(dur / 20)) if cfg["cada"] < 8 else 1
    for t in batidas(sinal, sr, quantas, falas=[(w["i"], w["f"]) for w in _palavras(tl)]):
        if cabe(t) and cabe(t - 1.0, 0.6):
            por(t, "impacto", "auge da ação")
            subidas.append((t, "subida-1", "antes do auge"))
            ocupado[-1] = (t - 1.0, t)
    for f in fx:
        if f["tipo"] == "carimbo" and cabe(f["inicio"], 1.0):
            por(f["inicio"], "impacto", "carimbo")
    for a, _ in timeline.janelas_de_cena(tl):
        if cabe(a, 1.0):
            por(a, "passada", "troca de cena")
    # palavra forte acende na legenda: um estalo, bem espaçados para não cansar
    selos = [(f["inicio"], "selo") for f in fx if f["tipo"] == "selo"]
    fortes = [(w["i"], "palavra forte") for w in _palavras(tl) if _palavra_forte(w["p"])]
    ultimo = -99.0
    for t, motivo in sorted(selos + fortes):
        if t - ultimo >= cfg["cada"] * 1.9 and cabe(t) and len(plano) < maximo:
            por(t, "estalo", motivo)
            ultimo = t
    zooms = sorted((f["inicio"], f["fim"]) for f in fx if f["tipo"] == "zoom")
    for a, _ in zooms:
        if cabe(a) and len(plano) < maximo:
            por(a, "passada", "zoom")
    # buraco grande sem nenhum efeito: usa a mudança de imagem mais perto do meio dele
    reservas = ([(b, "passada", "volta do zoom") for _, b in zooms]
                + [(c["inicio"], "passada", "corte seco") for c in timeline.faixa(tl, "apresentador")["clipes"][1:]]
                + [(c["inicio"], "estalo", "legenda") for c in timeline.faixa(tl, "legendas")["clipes"]])
    for _ in range(maximo):
        bordas = sorted(ocupado) + [(dur, dur)]
        buraco, a, b = max((y[0] - x[1], x[1], y[0]) for x, y in zip(bordas, bordas[1:]))
        opcoes = [r for r in reservas if cabe(r[0]) and a < r[0] < b]
        if buraco < cfg["cada"] * 1.4 or not opcoes or len(plano) >= maximo:
            break
        por(*min(opcoes, key=lambda r: abs(r[0] - (a + b) / 2) + (0.5 if r[1] == "estalo" else 0)))
    return [bloco(nome, t, motivo, dur) for t, nome, motivo in sorted(plano + subidas, key=lambda p: (p[0], p[1]))]


def bloco(nome, instante, motivo="", dur=None):
    """O bloco de um efeito na faixa de áudio, com o auge do som caindo no ``instante``."""
    x, auge, _ = som(nome)
    if nome.startswith("subida"):
        auge = len(x) / SR                                      # a subida termina na batida
    ini = max(0.0, instante - auge)
    fim = ini + len(x) / SR
    return {"tipo": "efeito", "som": nome, "inicio": round(ini, 3), "fim": round(min(fim, dur or fim), 3),
            "label": SONS[nome][0] + (f" · {motivo}" if motivo else ""), "ganho_db": 0.0,
            "midia": {"url": _url(arquivo(nome))}}


def _url(caminho):
    from .pipeline import Contexto
    try:
        return Contexto.url(caminho)
    except ValueError:                                          # fora da pasta do programa (só nos testes)
        return ""


def efeitos_da(tl):
    """Os blocos de efeito que valem no render (nenhum quando estão desligados)."""
    if forca_de(tl.get("audio")) == "desligado":
        return []
    return [c for c in timeline.faixa(tl, "audio")["clipes"] if c.get("tipo") == "efeito" and c.get("som") in SONS]


def replanejar(tl, wav):
    """Refaz os efeitos de uma edição (força nova em Configurações). ``wav`` é o som do bruto em 16 kHz."""
    faixa = timeline.faixa(tl, "audio")
    faixa["clipes"] = [c for c in faixa["clipes"] if c.get("tipo") != "efeito"]
    forca = forca_de(tl["audio"])
    plano = []
    if forca != "desligado" and wav.exists() and tl.get("cortes"):
        sinal, sr = sintese.ler_wav_mono(wav)
        sinal = sem_pausas(sinal, sr, tl["cortes"])
        plano = planejar(tl, sinal, sr, forca)
        for k, c in enumerate(plano, 1):
            c["id"] = f"e{k}"
        for c, _, ganho, _ in ganhos(tl, sinal, sr, plano):       # a prévia do navegador toca com o mesmo volume
            c["previa_db"] = round(ganho, 1)
    return plano


def ganhos(tl, cama, sr, blocos=None):
    """[(bloco, instante do auge, ganho em dB, tem fala)] de cada efeito, pelo som do jogo em volta dele."""
    cfg = FORCAS[forca_de(tl.get("audio"))]
    blocos = efeitos_da(tl) if blocos is None else blocos
    if not blocos:
        return []
    faladas = [(w["i"] - 0.05, w["f"] + 0.05) for w in _palavras(tl)]
    amostras = [nivel(cama, sr, t, t + 0.5) for t in np.arange(0, max(0.5, len(cama) / sr - 0.5), 1.0)]
    geral = _db(np.mean([10 ** (v / 10) for v in amostras]))
    out = []
    for c in blocos:
        x, auge, volume = som(c["som"])
        t = c["inicio"] + auge
        fala = any(a <= t <= b for a, b in faladas)
        margem = cfg["margem_fala"] if fala else cfg["margem"]
        em_volta = max(nivel(cama, sr, u, u + 0.1) for u in (t - 0.15, t - 0.1, t - 0.05, t, t + 0.05))
        alvo = min(-5.0, max(em_volta + margem, geral + cfg["piso"]))
        if c["som"].startswith("subida"):
            alvo -= SUBIDA_ABAIXO
        out.append((c, t, alvo - volume + float(c.get("ganho_db") or 0), fala))
    return out


def onda(tl, barras_por_segundo=25):
    """O desenho dos efeitos no tempo (0 a 100), para o medidor EFEITOS mexer com o som de verdade."""
    dur = float(tl["projeto"]["duracao"])
    n = max(1, int(dur * barras_por_segundo))
    v = np.zeros(n)
    for c in efeitos_da(tl):
        x = np.abs(som(c["som"])[0]).max(axis=1)
        for k, p in enumerate(np.array_split(x, max(1, int(len(x) / SR * barras_por_segundo)))):
            i = int(c["inicio"] * barras_por_segundo) + k
            if i < n:
                v[i] = max(v[i], float(p.max()))
    return {"picos": [int(round(min(1.0, x) * 100)) for x in v], "duracao": dur}


# --------------------------------------------------------------------------- #
# Volume (LUFS) e limitador
# --------------------------------------------------------------------------- #
BLOCO = SR * 20                  # o áudio é tratado em pedaços de 20 s: vídeo longo não estoura a memória


def _curva_k(n):
    """O filtro K da norma BS.1770 (o ouvido humano), já na frequência."""
    z = np.exp(-1j * 2 * np.pi * np.fft.rfftfreq(n, 1.0))
    a = (1.53512485958697 - 2.69169618940638 * z + 1.19839281085285 * z ** 2) / (1 - 1.69065929318241 * z + 0.73248077421585 * z ** 2)
    b = (1 - 2 * z + z ** 2) / (1 - 1.99004745483398 * z + 0.99007225036621 * z ** 2)
    return np.abs(a * b).astype(np.float32)


def _energia(x):
    """Energia (já com o filtro K) de cada 100 ms do áudio."""
    passo, margem = SR // 10, SR // 2
    n = len(x) // passo
    out = np.zeros(max(1, n))
    curva, tam = None, 0
    for i in range(0, n * passo, BLOCO):
        a, b = max(0, i - margem), min(len(x), i + BLOCO + margem)
        y = np.asarray(x[a:b], dtype=np.float32)
        if tam != len(y):
            curva, tam = _curva_k(len(y)), len(y)
        y = np.fft.irfft(np.fft.rfft(y, axis=0) * curva[:, None], tam, axis=0)[i - a:]
        q = min(BLOCO, n * passo - i) // passo
        out[i // passo:i // passo + q] = (y[: q * passo] ** 2).reshape(q, passo, -1).mean(axis=1).sum(axis=1)
    return out


def _lufs_de(energia):
    if energia.size < 4:
        energia = np.pad(energia, (0, 4 - energia.size), mode="edge")
    j = np.convolve(energia, np.ones(4) / 4, mode="valid")       # janelas de 400 ms a cada 100 ms
    vale = j[-0.691 + 10 * np.log10(j + 1e-12) > -70]
    if not vale.size:
        return -70.0
    corte = -0.691 + 10 * math.log10(vale.mean()) - 10
    vale = vale[-0.691 + 10 * np.log10(vale) > corte]
    return -0.691 + 10 * math.log10(vale.mean())


def lufs(x):
    """Volume integrado (LUFS) do áudio estéreo a 48 kHz: a medida que as redes usam."""
    return _lufs_de(_energia(x))


def _interpolar(curva, passo, i, n):
    """A curva de controle (um valor a cada ``passo`` amostras) nas amostras i..i+n."""
    return np.interp(np.arange(i, i + n) / passo, np.arange(curva.size), curva).astype(np.float32)


def _multiplicar(x, curva, passo):
    for i in range(0, len(x), BLOCO):
        y = x[i:i + BLOCO]
        y *= _interpolar(curva, passo, i, len(y))[:, None]


def _nivelar(cama):
    """Aproxima as partes baixas das altas, devagar (no máximo +5 / -3 dB): a fala calma não some no celular."""
    e = _energia(cama)
    if e.size < 10:
        return
    geral = _lufs_de(e)
    lento = -0.691 + 10 * np.log10(np.convolve(np.pad(e, 15, mode="edge"), np.ones(31) / 31, mode="valid") + 1e-12)
    ajuste = np.where(lento > geral - 22, np.clip((geral - lento) * 0.45, -3.0, 5.0), 0.0)
    ajuste = np.convolve(np.pad(ajuste, 5, mode="edge"), np.ones(11) / 11, mode="valid")
    _multiplicar(cama, 10 ** (ajuste / 20), SR // 10)


TETO = 10 ** (-3.0 / 20)         # nada passa disto: o AAC e a volta para analógico somam até 2,5 dB no pico
MS = SR // 1000


def _picos_ms(x):
    n = -(-len(x) // MS)
    out = np.zeros(n, dtype=np.float32)
    for i in range(0, n * MS, BLOCO):
        y = np.abs(np.asarray(x[i:i + BLOCO])).max(axis=1)
        y = np.pad(y, (0, -len(y) % MS))
        out[i // MS:i // MS + len(y) // MS] = y.reshape(-1, MS).max(axis=1)
    return out


def _limitador(picos, ganho):
    """Curva (1 ponto por milissegundo) que segura os picos no teto: desce antes do pico e volta em ~90 ms."""
    frente = 5
    precisa = np.minimum(1.0, TETO / np.maximum(picos * ganho, 1e-9))
    largo = np.pad(precisa, frente + 1, mode="edge")
    menor = np.min(np.lib.stride_tricks.sliding_window_view(largo, 2 * frente + 3), axis=1)
    if menor.min() >= 1.0:
        return menor
    volta = 1 - math.exp(-1 / 90)
    out, g = np.empty_like(menor), 1.0
    for k, m in enumerate(menor.tolist()):
        g = min(m, g + (1.0 - g) * volta)
        out[k] = g
    return np.convolve(np.pad(out, frente, mode="edge"), np.ones(2 * frente + 1) / (2 * frente + 1), mode="valid")


# --------------------------------------------------------------------------- #
# A mesa de som
# --------------------------------------------------------------------------- #
CONTROLE = SR // 100             # as curvas de volume têm um ponto a cada 10 ms


def emendar(bruto, regioes, ganho_db=0.0, criar=None):
    """O som do bruto (int16 estéreo, 48 kHz) só com os trechos que ficam, sem estalo nas emendas."""
    quadro = SR // config.FPS                                   # 1600 amostras: som e imagem cortam juntos
    partes = [(int(round(a * config.FPS)) * quadro, int(round(b * config.FPS)) * quadro) for a, b in regioes]
    n = sum(b - a for a, b in partes)
    cama = (criar or (lambda m: np.zeros((m, 2), dtype=np.float32)))(n)
    ganho = 10 ** (ganho_db / 20) / 32768.0
    suave = np.linspace(0, 1, SR // 250, dtype=np.float32)[:, None]        # 4 ms
    o = 0
    for k, (a, b) in enumerate(partes):
        for i in range(a, b, BLOCO):
            j = min(b, i + BLOCO)
            y = bruto[i:j]
            cama[o + i - a:o + i - a + len(y)] = y.astype(np.float32) * ganho
        m = min(len(suave), (b - a) // 2)
        if k:
            cama[o:o + m] *= suave[:m]
        if k + 1 < len(partes):
            cama[o + b - a - m:o + b - a] *= suave[:m][::-1]
        o += b - a
    return cama


def recuo_do_jogo(tl, lista, duracao):
    """O volume do jogo a cada 10 ms: ele abre espaço para cada efeito e volta (metade disso se tem fala)."""
    curva = np.zeros(int(duracao * SR / CONTROLE) + 2)
    seg = np.arange(curva.size) * CONTROLE / SR
    abaixa = FORCAS[forca_de(tl.get("audio"))].get("abaixa", 0)
    for c, t, _, fala in lista:
        tempos, parte = RECUOS[c["som"].rpartition("-")[0]]
        forma = np.interp(seg - t, tempos, [0, 1, 1, 0])
        curva = np.maximum(curva, abaixa * parte * (0.5 if fala else 1.0) * forma)
    return (10 ** (-curva / 20)).astype(np.float32)


def _apitar(cama, bips, geral):
    """Cobre cada palavrão com o apito: o som original some inteiro naquele pedacinho."""
    suave = np.linspace(1, 0, SR // 250, dtype=np.float32)[:, None]
    for a, b in bips:
        i, j = max(0, int(a * SR)), min(len(cama), int(b * SR))
        if j - i < len(suave) * 3:
            continue
        alvo = min(-9.0, max(nivel(cama, SR, a - 0.5, b + 0.5) - 1.0, geral - 6.0))
        tom = sintese.bip((j - i) / SR)[: j - i]
        cama[i:i + len(suave)] *= suave
        cama[i + len(suave):j - len(suave)] = 0
        cama[j - len(suave):j] *= suave[::-1]
        cama[i:i + len(tom)] += tom * 10 ** ((alvo + 3.9) / 20)               # o apito tem -3,9 dB de volume


def _curva_da_trilha(cama, musica_db, abaixar, dur):
    """O volume da trilha a cada 10 ms: some atrás da voz e do jogo, com entrada e saída suaves."""
    n = len(cama) // CONTROLE + 2
    curva = np.full(n, 10 ** (musica_db / 20), dtype=np.float32)
    if abaixar:
        rms = np.zeros(n)
        for i in range(0, len(cama), BLOCO):
            y = np.asarray(cama[i:i + BLOCO]).mean(axis=1)
            y = np.pad(y, (0, -len(y) % CONTROLE)).reshape(-1, CONTROLE)
            rms[i // CONTROLE:i // CONTROLE + len(y)] = np.sqrt((y ** 2).mean(axis=1))
        limiar, sobe, desce = 0.015, 1 - math.exp(-10 / 20), 1 - math.exp(-10 / 400)
        nivel_, menos = 0.0, np.zeros(n)
        for k, v in enumerate(rms.tolist()):
            nivel_ += (v - nivel_) * (sobe if v > nivel_ else desce)
            if nivel_ > limiar:
                menos[k] = 20 * math.log10(nivel_ / limiar) * 0.9
        curva *= 10 ** (-menos / 20)
    t = np.arange(n) * CONTROLE / SR
    return curva * np.clip(t / 1.2, 0, 1) * np.clip((dur - t) / 1.8, 0, 1)


def montar(tl, cama, musica, saida):
    """Grava em ``saida`` (wav 48 kHz estéreo) o áudio final do corte e devolve as medidas.

    ``cama`` é o som do vídeo já sem as pausas (``emendar``) e é modificada aqui; ``musica`` é a
    trilha em int16 estéreo, do tamanho do vídeo, ou None.
    """
    audio = tl["audio"]
    dur = len(cama) / SR
    if audio.get("loudnorm", True):
        _nivelar(cama)
    bips = [(float(a), float(b)) for a, b in audio.get("bips") or []] if audio.get("censura", True) else []
    if bips:
        _apitar(cama, bips, nivel(cama[::3], SR // 3, 0, dur) if dur < 600 else -24.0)
    trilha = _curva_da_trilha(cama, float(audio.get("musica_db", -16)), audio.get("ducking", True), dur) \
        if musica is not None else None
    lista = ganhos(tl, cama, SR)
    if lista:
        _multiplicar(cama, recuo_do_jogo(tl, lista, dur), CONTROLE)
    if trilha is not None:
        for i in range(0, min(len(cama), len(musica)), BLOCO):
            y = musica[i:min(i + BLOCO, len(cama))].astype(np.float32) / 32768.0
            cama[i:i + len(y)] += y * _interpolar(trilha, CONTROLE, i, len(y))[:, None]
    for c, _, ganho, _ in lista:
        x = som(c["som"])[0]
        i = int(round(c["inicio"] * SR))
        n = min(len(x), len(cama) - i, max(0, int((c["fim"] - c["inicio"]) * SR) + SR // 50))
        if n > 0:
            cama[i:i + n] += x[:n] * 10 ** (ganho / 20)

    # volume final: um ganho só para o corte inteiro (nada de achatar o efeito) e o limitador nos picos
    picos = _picos_ms(cama)
    ganho, curva = 1.0, None
    if audio.get("loudnorm", True):
        energia = _energia(cama)
        alvo, medido = float(audio.get("alvo_lufs", -14)), _lufs_de(energia)
        if medido > -60:
            ganho = 10 ** (min(24.0, alvo - medido) / 20)
            for _ in range(3):                                  # o limitador tira um pouco do volume: corrige
                curva = _limitador(picos, ganho)
                c100 = curva[: len(curva) // 100 * 100].reshape(-1, 100)
                m = min(len(energia), len(c100))
                obtido = _lufs_de(energia[:m] * (c100[:m] ** 2).mean(axis=1) * ganho ** 2)
                if abs(alvo - obtido) < 0.15:
                    break
                ganho *= 10 ** (max(-3.0, min(3.0, alvo - obtido)) / 20)
    curva = _limitador(picos, ganho)
    _gravar(saida, cama, ganho, curva)
    return {"efeitos": len(lista), "bips": len(bips), "ganho_db": round(20 * math.log10(ganho), 1),
            "segurou_db": round(20 * math.log10(max(1e-6, float(curva.min()))), 1)}


def _gravar(saida, x, ganho, curva):
    with wave.open(str(saida), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        for i in range(0, len(x), BLOCO):
            y = np.asarray(x[i:i + BLOCO]) * ganho
            # o ponto k da curva é o milissegundo k inteiro: o meio dele é a referência
            g = np.interp((np.arange(i, i + len(y)) - MS / 2) / MS, np.arange(curva.size), curva).astype(np.float32)
            w.writeframes((np.clip(y * g[:, None], -1, 1) * 32767).astype("<i2").tobytes())
