"""Onde o streamer reage: risada, susto, grito, espanto.

Duas pistas, sem internet nem modelo novo:

* **O som** (``mapa_de_reacao``): quem reage fala mais alto e mais agudo do que vinha falando. Tiro e motor também
  são altos, mas são ruído; a voz tem um tom que se repete. Só conta o que tem tom de voz.
* **A fala** (``contar``): "meu Deus", "caraca", "que isso", "bizarro", "kkk"…

O mapa compara o vídeo com ele mesmo: a reação é a voz fora do normal DAQUELA pessoa.
"""
import re

import numpy as np

from . import texto

# Comparadas sem acento e por palavra inteira: "corre" não pode contar em "correto".
PALAVRAS = ("caramba", "caraca", "caracas", "nossa", "socorro", "bizarro", "bizarra", "insano", "insana", "absurdo", "surreal",
            "genial", "engracado", "hilario", "sensacional", "inacreditavel", "impossivel", "credo", "eita", "opa", "uau",
            "vixe", "oxe", "putz", "puts", "aff", "medo", "susto", "assustei", "chorando", "rindo", "ri", "lindo", "perfeito")
FRASES = ("meu deus", "que isso", "que e isso", "o que e isso", "na moral", "nao acredito", "nao e possivel", "ta maluco",
          "ta louco", "que loucura", "que susto", "olha isso", "olha so", "olha la", "sem condicoes", "muito bom", "que massa",
          "que foda", "nao pensei", "ta de brincadeira", "ai meu", "mano do ceu", "nossa senhora", "como assim", "por que isso")
_RISO = re.compile(r"k{3,}|(ha){2,}h?|(he){2,}h?|(hua)+|(rs){2,}")

SR = 16000
PASSO = 0.05                  # segundos entre uma medida e outra
VOZ = (90.0, 600.0)           # tons de voz humana, do grave ao grito


def contar(normais):
    """Quantas reações tem uma lista de palavras já normalizadas (sem acento nem pontuação)."""
    t = " " + " ".join(p for p in normais if p) + " "
    frases = 0
    for f in FRASES:
        n = t.count(f" {f} ")
        if n:
            frases += n
            t = t.replace(f" {f} ", " | ")                 # "nossa senhora" não conta de novo em "nossa"
    soltas = {}
    for p in t.split():
        if p in PALAVRAS or _RISO.fullmatch(p):
            soltas[p] = min(3, soltas.get(p, 0) + 1)       # "bizarro, bizarro, bizarro" é uma reação só, bem forte
    return frases + sum(soltas.values())


def _medir(x):
    """(tom, firmeza do tom, volume em dB) a cada ``PASSO`` de um pedaço de som em 16 kHz."""
    janela, salto = int(SR * 0.04), int(SR * PASSO)
    n = (len(x) - janela) // salto + 1
    if n <= 0:
        return (np.zeros(0),) * 3
    idx = np.arange(janela)[None, :] + salto * np.arange(n)[:, None]
    q = x[idx] - x[idx].mean(axis=1, keepdims=True)
    db = 20 * np.log10(np.sqrt((q ** 2).mean(axis=1)) + 1e-6)
    q = q * np.hanning(janela)
    # autocorrelação pelo espectro: um tom que se repete dá um pico alto no atraso dele; tiro e motor não dão
    esp = np.abs(np.fft.rfft(q, 2048, axis=1)) ** 2
    auto = np.fft.irfft(esp, axis=1)
    base = np.fft.irfft(np.abs(np.fft.rfft(np.hanning(janela), 2048)) ** 2)
    a, b = int(SR / VOZ[1]), int(SR / VOZ[0])
    norma = auto[:, a:b] / (auto[:, :1] + 1e-9) * (base[0] / base[a:b])
    k = norma.argmax(axis=1)
    return SR / (k + a), norma[np.arange(n), k], db


def mapa_de_reacao(wav):
    """Quanto o streamer está reagindo em cada segundo do vídeo, de 0 a 1. Lê o .wav (16 kHz, mono) aos poucos."""
    import wave
    try:
        arq = wave.open(str(wav), "rb")
    except (OSError, wave.Error):
        return []
    tons, firmes, dbs = [], [], []
    por_s = int(round(1 / PASSO))
    with arq:
        if arq.getframerate() != SR or arq.getnchannels() != 1:
            return []
        while True:
            x = np.frombuffer(arq.readframes(SR * 60), dtype=np.int16).astype(np.float32) / 32768.0
            if len(x) < SR // 2:
                break
            quadros = max(1, int(np.ceil(len(x) / SR))) * por_s
            t, f, d = (np.pad(v, (0, max(0, quadros - len(v))))[:quadros] for v in _medir(x))
            tons.append(t)
            firmes.append(f)
            dbs.append(np.where(d == 0, -120.0, d))
    if not tons:
        return []
    tom, firme, db = np.concatenate(tons), np.concatenate(firmes), np.concatenate(dbs)
    voz = (firme > 0.55) & (db > np.percentile(db, 30))
    if voz.sum() < 3 * por_s:                                # quase ninguém fala: não há com o que comparar
        return [0.0] * (len(tom) // por_s)
    # o normal é o de perto (1 minuto para cada lado): numa live longa o volume e até a pessoa mudam
    semi, alto = np.zeros(len(tom)), np.zeros(len(tom))
    bloco, volta = 10 * por_s, 60 * por_s
    for k in range(0, len(tom), bloco):
        perto = slice(max(0, k - volta), k + bloco + volta)
        v = voz[perto] if voz[perto].sum() >= 3 * por_s else None
        tons_perto, db_perto = (tom[voz], db[voz]) if v is None else (tom[perto][v], db[perto][v])
        semi[k:k + bloco] = 12 * np.log2(np.maximum(tom[k:k + bloco], 1.0) / np.median(tons_perto))
        alto[k:k + bloco] = db[k:k + bloco] - np.median(db_perto)
    forca = np.where(voz, np.clip((semi - 2) / 8, 0, 1) * 0.6 + np.clip((alto - 2) / 10, 0, 1) * 0.4, 0.0)
    por_segundo = forca.reshape(-1, por_s).mean(axis=1)
    suave = np.convolve(por_segundo, np.ones(3) / 3, mode="same")
    # precisa sair do normal: só o topo do próprio vídeo chega perto de 1
    piso, topo = np.percentile(suave, 50), max(0.12, np.percentile(suave, 98))
    return [round(float(v), 3) for v in np.clip((suave - piso) / max(0.05, topo - piso), 0, 1)]


def normalizar(p):
    return texto.normalizar(texto.limpar_palavra(p))
