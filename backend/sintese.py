"""Som feito do zero com numpy, para o sistema nunca precisar de serviço pago
nem de download para ter trilha:

* ``trilha``  uma base calma de 90 BPM com batida suave (livre de direitos: nós fizemos)
* ``whoosh`` / ``pop``  os efeitos pequenos nas trocas de cena e nos selos
* ``voz_demo``  uma voz parecida com fala para a demonstração (sem TTS): uma
  sílaba com formantes por grupo de vogais, com pausas onde o roteiro tem
"""
import math
import re
import wave

import numpy as np

SR = 48000


def salvar_wav(caminho, sinal, sr=SR):
    """Sinal float mono ou estéreo (-1..1) para WAV de 16 bits."""
    x = np.asarray(sinal, dtype=np.float32)
    x = np.clip(x, -1.0, 1.0)
    canais = 1 if x.ndim == 1 else x.shape[1]
    pcm = (x * 32767).astype("<i2")
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(canais)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return caminho


def ler_wav_mono(caminho):
    """(amostras float32 mono, taxa de amostragem) de um WAV de 16 bits."""
    with wave.open(str(caminho), "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        canais = w.getnchannels()
        dados = np.frombuffer(w.readframes(n), dtype="<i2").astype(np.float32) / 32768.0
    if canais > 1:
        dados = dados.reshape(-1, canais).mean(axis=1)
    return dados, sr


def picos(sinal, n_barras):
    """Pico de cada fatia, inteiros de 0 a 100 (o que as ondas desenham)."""
    x = np.abs(np.asarray(sinal, dtype=np.float32))
    if x.size == 0 or n_barras <= 0:
        return []
    n = min(n_barras, x.size)
    fatias = np.array_split(x, n)
    p = np.array([f.max() if f.size else 0.0 for f in fatias])
    topo = float(np.percentile(p, 99.5)) or float(p.max()) or 1.0
    return [int(min(100, round(v / topo * 100))) for v in p]


# --------------------------------------------------------------------------- #
# Música
# --------------------------------------------------------------------------- #
_NOTAS = {"A": 57, "F": 53, "C": 48, "G": 55, "D": 50, "E": 52}


def _midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def trilha(duracao, bpm=90, seed=7):
    """Base estéreo + bumbo suave + chimbal, ``duracao`` segundos, cerca de -18 LUFS."""
    rng = np.random.default_rng(seed)
    n = int(duracao * SR)
    out = np.zeros(n, dtype=np.float32)
    batida = 60.0 / bpm
    compasso = batida * 4
    progressao = [("A", "m"), ("F", ""), ("C", ""), ("G", "")]
    acorde_dur = compasso * 2
    i = 0
    while i * acorde_dur < duracao:
        raiz, tipo = progressao[i % len(progressao)]
        base = _NOTAS[raiz]
        notas = [base, base + (3 if tipo == "m" else 4), base + 7, base + 12]
        a = int(i * acorde_dur * SR)
        b = min(n, int((i + 1) * acorde_dur * SR) + int(0.4 * SR))
        tt = np.arange(b - a) / SR
        env = np.minimum(1.0, tt / 0.8) * np.minimum(1.0, (tt[-1] - tt + 1e-3) / 0.6)
        seg = np.zeros(b - a, dtype=np.float32)
        for k, nota in enumerate(notas):
            f = _midi(nota)
            for det in (-0.12, 0.12):
                ff = f * 2 ** (det / 12)
                ph = rng.uniform(0, 2 * math.pi)
                # base suave "quase triangular": fundamental + um toque do 2º e do 3º harmônicos
                seg += (np.sin(2 * math.pi * ff * tt + ph) + 0.18 * np.sin(4 * math.pi * ff * tt + ph)
                        + 0.06 * np.sin(6 * math.pi * ff * tt)) * (0.11 if k < 3 else 0.06)
        out[a:b] += seg * env
        i += 1
    # baixo na tônica, uma nota por tempo
    k = 0
    while k * batida < duracao:
        raiz, _ = progressao[int(k * batida // acorde_dur) % len(progressao)]
        f = _midi(_NOTAS[raiz] - 12)
        a = int(k * batida * SR)
        b = min(n, a + int(batida * 0.9 * SR))
        tt = np.arange(b - a) / SR
        out[a:b] += 0.16 * np.sin(2 * math.pi * f * tt) * np.exp(-tt * 2.4)
        k += 1
    # bumbo no 1 e no 3, chimbal nos contratempos
    k = 0
    while k * batida < duracao:
        a = int(k * batida * SR)
        if k % 2 == 0:
            b = min(n, a + int(0.25 * SR))
            tt = np.arange(b - a) / SR
            f = 55 + 70 * np.exp(-tt * 30)
            out[a:b] += 0.42 * np.sin(2 * math.pi * np.cumsum(f) / SR) * np.exp(-tt * 14)
        h = int((k + 0.5) * batida * SR)
        if h < n:
            b = min(n, h + int(0.05 * SR))
            ruido = rng.standard_normal(b - h).astype(np.float32)
            ruido = ruido - np.convolve(ruido, np.ones(6) / 6, mode="same")   # passa-alta simples
            out[h:b] += 0.05 * ruido * np.exp(-np.arange(b - h) / SR * 70)
        k += 1
    fade = int(min(2.0, duracao / 4) * SR)
    out[:fade] *= np.linspace(0, 1, fade)
    out[-fade:] *= np.linspace(1, 0, fade)
    out /= max(1e-6, np.abs(out).max())
    out *= 0.5
    esquerda = out
    direita = np.roll(out, int(0.012 * SR))   # atraso mínimo: um pouco de largura
    return np.stack([esquerda, direita], axis=1)


def whoosh(dur=0.45, seed=3):
    rng = np.random.default_rng(seed)
    n = int(dur * SR)
    ruido = rng.standard_normal(n).astype(np.float32)
    out = np.zeros(n, dtype=np.float32)
    bloco = 512
    for i in range(0, n, bloco):
        pos = i / n
        janela = max(2, int(40 - 36 * math.sin(math.pi * pos)))   # mais brilhante no meio
        seg = ruido[i:i + bloco]
        out[i:i + bloco] = np.convolve(seg, np.ones(janela) / janela, mode="same")
    env = np.sin(np.linspace(0, math.pi, n)) ** 2
    out *= env
    return out / max(1e-6, np.abs(out).max()) * 0.7


def pop(dur=0.14):
    n = int(dur * SR)
    tt = np.arange(n) / SR
    f = 900 * np.exp(-tt * 18) + 220
    sinal = np.sin(2 * math.pi * np.cumsum(f) / SR) * np.exp(-tt * 28)
    return (sinal / max(1e-6, np.abs(sinal).max()) * 0.6).astype(np.float32)


# --------------------------------------------------------------------------- #
# Voz da demonstração
# --------------------------------------------------------------------------- #
_VOGAIS = "aeiouáàâãéêíóôõúü"
_FORMANTES = {
    "a": (800, 1250, 2550), "e": (480, 1900, 2550), "i": (300, 2250, 3000),
    "o": (500, 900, 2450), "u": (340, 800, 2300),
}
_BASE = {"á": "a", "à": "a", "â": "a", "ã": "a", "é": "e", "ê": "e", "í": "i",
         "ó": "o", "ô": "o", "õ": "o", "ú": "u", "ü": "u"}


def silabas(palavra):
    grupos = re.findall(f"[{_VOGAIS}]+", palavra.lower())
    return max(1, len(grupos)), [_BASE.get(g[0], g[0]) for g in grupos] or ["a"]


def _silaba(dur, f0_ini, f0_fim, vogal, consoante, rng):
    n = int(dur * SR)
    if n <= 0:
        return np.zeros(0, dtype=np.float32)
    f0 = np.linspace(f0_ini, f0_fim, n) * (1 + 0.012 * np.sin(np.arange(n) / SR * 2 * math.pi * 5.5))
    fase = 2 * math.pi * np.cumsum(f0) / SR
    formantes = _FORMANTES.get(vogal, _FORMANTES["a"])
    sinal = np.zeros(n, dtype=np.float32)
    f_med = float(np.mean(f0))
    for k in range(1, 26):
        fk = k * f_med
        if fk > 4200:
            break
        ganho = sum(math.exp(-((fk - fm) ** 2) / (2 * (90 + 30 * j) ** 2)) / (1 + 0.6 * j)
                    for j, fm in enumerate(formantes))
        ganho = 0.12 / k + ganho
        sinal += ganho * np.sin(k * fase)
    tt = np.arange(n) / SR
    env = np.minimum(1.0, tt / 0.025) * np.minimum(1.0, (tt[-1] - tt + 1e-4) / 0.045)
    sinal *= env
    if consoante:
        m = min(n, int(0.035 * SR))
        burst = rng.standard_normal(m).astype(np.float32)
        if consoante in "sfxzcç":
            burst = burst - np.convolve(burst, np.ones(4) / 4, mode="same")
            burst *= 0.5
        else:
            burst *= np.exp(-np.arange(m) / SR * 120) * 0.8
        sinal[:m] = sinal[:m] * np.linspace(0.2, 1, m) + burst * 0.35
    return sinal


def voz_demo(frases, seed=11):
    """Áudio parecido com fala para o roteiro da demonstração e o tempo exato de cada palavra.

    ``frases``: [(texto, pausa_depois_em_segundos)].
    Devolve (amostras mono float32, [{"p", "i", "f"}]).
    """
    rng = np.random.default_rng(seed)
    pedacos = [np.zeros(int(0.6 * SR), dtype=np.float32)]
    t = 0.6
    palavras = []
    for texto, pausa in frases:
        tokens = texto.split()
        n_tok = len(tokens)
        for idx, tok in enumerate(tokens):
            limpa = re.sub(r"[^\wáàâãéêíóôõúüç]", "", tok.lower())
            n_sil, vogais = silabas(limpa or "a")
            dur_sil = 0.155 if n_sil > 1 else 0.19
            # entonação da frase: o tom desce, sobe um pouco em perguntas e ênfases
            pos = idx / max(1, n_tok - 1)
            f0 = 168 - 38 * pos + rng.uniform(-6, 6)
            ini = t
            for s in range(n_sil):
                cons = limpa[0] if (s == 0 and limpa and limpa[0] not in _VOGAIS) else ""
                seg = _silaba(dur_sil * rng.uniform(0.85, 1.15), f0, f0 - 6, vogais[min(s, len(vogais) - 1)], cons, rng)
                pedacos.append(seg)
                t += seg.size / SR
                f0 -= 3
            palavras.append({"p": tok, "i": round(ini, 3), "f": round(t, 3)})
            gap = 0.05
            if tok.endswith(","):
                gap = 0.24
            pedacos.append(np.zeros(int(gap * SR), dtype=np.float32))
            t += gap
        if pausa:
            pedacos.append(np.zeros(int(pausa * SR), dtype=np.float32))
            t += pausa
    pedacos.append(np.zeros(int(0.8 * SR), dtype=np.float32))
    sinal = np.concatenate(pedacos)
    sinal /= max(1e-6, np.abs(sinal).max())
    sinal *= 0.72
    sinal += rng.standard_normal(sinal.size).astype(np.float32) * 0.0025   # som ambiente da sala
    return sinal.astype(np.float32), palavras
