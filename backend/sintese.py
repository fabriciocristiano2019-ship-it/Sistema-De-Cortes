"""Som feito do zero com numpy, para o sistema nunca precisar de serviço pago
nem de download para ter trilha:

* ``trilha``  uma base calma de 90 BPM com batida suave (livre de direitos: nós fizemos)
* ``impacto`` / ``passada`` / ``subida`` / ``estalo``  os efeitos dos cortes, em camadas
* ``bip``  o apito que cobre o palavrão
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
# Efeitos dos cortes: cada um é feito de camadas (grave que se sente no fone, corpo médio que
# aparece no alto-falante do celular e um estalo no ataque), em estéreo, com o pico em 0,9
# --------------------------------------------------------------------------- #
def _tempo(dur):
    return np.arange(int(dur * SR), dtype=np.float32) / SR


def _ruido(dur, seed):
    return np.random.default_rng(seed).standard_normal(int(dur * SR)).astype(np.float32)


def _faixa(x, baixo, alto):
    """Deixa passar só as frequências entre ``baixo`` e ``alto`` (Hz), com as beiradas suaves."""
    n = x.size
    f = np.fft.rfftfreq(n, 1 / SR)
    sobe = 1 / (1 + (baixo / np.maximum(f, 1e-3)) ** 6)
    desce = 1 / (1 + (f / alto) ** 6)
    return np.fft.irfft(np.fft.rfft(x) * np.sqrt(sobe * desce), n).astype(np.float32)


def _varredura(x, centros, largura=0.55):
    """Filtro que anda: o centro da faixa segue ``centros`` (Hz) ao longo do som, como o vento de algo passando."""
    q, passo = 1024, 256
    jan = np.hanning(q + 1)[:-1].astype(np.float32)
    cheio = np.concatenate([np.zeros(q, dtype=np.float32), x, np.zeros(q, dtype=np.float32)])
    out = np.zeros_like(cheio)
    f = np.maximum(np.fft.rfftfreq(q, 1 / SR), 20.0)
    for i in range(0, cheio.size - q, passo):
        pos = min(1.0, max(0.0, (i + q / 2 - q) / max(1, x.size)))
        centro = float(np.interp(pos, np.linspace(0, 1, len(centros)), centros))
        ganho = np.exp(-0.5 * (np.log2(f / centro) / largura) ** 2)
        out[i:i + q] += np.fft.irfft(np.fft.rfft(cheio[i:i + q] * jan) * ganho, q).astype(np.float32) * jan
    return out[q:q + x.size]


def _norma(x, pico=0.9):
    return (x / max(1e-6, float(np.abs(x).max())) * pico).astype(np.float32)


def _encorpar(x, quanto_db):
    """Deixa o som mais cheio sem subir o pico (compressão + saturação leve), como nos pacotes de efeitos prontos.

    Um efeito só de pico some quando o limitador do vídeo segura os picos; o que o ouvido percebe é o corpo.
    """
    mono = x if x.ndim == 1 else np.abs(x).max(axis=1)
    k = max(1, int(0.004 * SR))
    env = np.sqrt(np.convolve(mono ** 2, np.ones(k, dtype=np.float32) / k, mode="same") + 1e-9)
    ganho = 10 ** (quanto_db / 20)
    aperta = ganho / np.maximum(1.0, env * ganho / 0.62)
    y = x * (aperta if x.ndim == 1 else aperta[:, None])
    return _norma(np.tanh(1.35 * y).astype(np.float32))


def _sala(x, seed, dur=0.45, quanto=0.14):
    """Um pouco de sala (eco curto e diferente em cada lado), para o som não ficar seco e parado no meio."""
    t = _tempo(dur)
    lados = []
    for k in range(2):
        eco = _faixa(_ruido(dur, seed + k), 250, 5200) * np.exp(-t * 11)
        eco /= max(1e-6, float(np.sqrt(np.sum(eco ** 2))))
        n = x.size + eco.size
        molhado = np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(eco, n), n)[: x.size].astype(np.float32)
        lados.append(x + quanto * molhado)
    return np.stack(lados, axis=1)


def impacto(variante=0):
    """Batida grave de trailer: marca o gancho e o auge da ação. Variantes: 0 longo, 1 curto e seco."""
    dur, cai = ((1.15, 5.2), (0.7, 9.0))[variante % 2]
    t = _tempo(dur)
    grave = np.sin(2 * math.pi * np.cumsum(46 + 120 * np.exp(-t * 24)) / SR) * np.exp(-t * cai)
    grave = np.tanh(grave * 2.0)
    pancada = np.tanh(2.2 * np.sin(2 * math.pi * np.cumsum(235 + 260 * np.exp(-t * 38)) / SR) * np.exp(-t * 11))
    corpo = _faixa(_ruido(dur, 21 + variante), 300, 1900) * np.exp(-t * 12) * 3.0     # o que o celular reproduz
    estalo_ = _faixa(_ruido(dur, 31 + variante), 2200, 9000) * np.exp(-t * 110) * 1.4
    resto = _faixa(_ruido(dur, 41 + variante), 180, 900) * np.exp(-t * 4.5) * 0.8
    x = 0.42 * grave + 0.62 * pancada + corpo + estalo_ + resto
    x *= np.minimum(1.0, t / 0.0012) * np.minimum(1.0, (dur - t) / 0.08)
    return _encorpar(_sala(_norma(x), 51 + variante), 7)


_PASSADAS = (                                            # duração, por onde o vento anda (Hz), onde é o auge
    (0.42, (420, 1500, 3400, 1300, 700), 0.55),
    (0.34, (700, 2600, 5200, 2300, 1200), 0.60),
    (0.52, (260, 900, 2300, 1000, 420), 0.50),
)


def passada(variante=0):
    """Vento de algo passando rápido (whoosh): acompanha o zoom e a troca de imagem. Três variantes."""
    dur, centros, auge = _PASSADAS[variante % len(_PASSADAS)]
    t = _tempo(dur)
    x = _varredura(_ruido(dur, 61 + variante), centros)
    p = t / dur
    env = np.where(p < auge, (p / auge) ** 2.4, np.maximum(0, (1 - p) / (1 - auge)) ** 1.7).astype(np.float32)
    sopro = np.sin(2 * math.pi * np.cumsum(np.interp(p, np.linspace(0, 1, len(centros)), centros) * 0.09) / SR)
    x = _norma(x) * env + 0.22 * sopro * env ** 1.5
    lado = p if variante % 2 == 0 else 1 - p              # atravessa a tela de um lado para o outro
    esq, dir_ = np.cos(lado * math.pi / 2) * 0.55 + 0.45, np.sin(lado * math.pi / 2) * 0.55 + 0.45
    return _encorpar(np.stack([x * esq, x * dir_], axis=1), 7)


def subida(dur=1.0):
    """Tensão que cresce e para de repente: vem logo antes do impacto."""
    t = _tempo(dur)
    p = t / dur
    vento = _norma(_varredura(_ruido(dur, 71), (350, 700, 1500, 3200, 6800), 0.7))
    f = 170 * 2 ** (2.1 * p)
    fase = 2 * math.pi * np.cumsum(f) / SR
    tom = sum(np.sin(k * fase) / k for k in range(1, 6))
    treme = 0.72 + 0.28 * np.sin(2 * math.pi * np.cumsum(6 + 16 * p) / SR)
    x = (0.75 * vento + 0.30 * tom * treme) * p ** 2.2
    x *= np.minimum(1.0, (dur - t) / 0.012)
    atraso = int(0.007 * SR)
    return _encorpar(np.stack([x, np.concatenate([np.zeros(atraso, dtype=np.float32), x[:-atraso]])], axis=1), 5)


def estalo(variante=0):
    """Estalo curto (pop) para a palavra forte que acende na legenda. Três alturas."""
    dur = 0.16
    t = _tempo(dur)
    base = (560, 690, 830)[variante % 3]
    f = base * (1 + 1.1 * (1 - np.exp(-t * 55)))
    x = np.sin(2 * math.pi * np.cumsum(f) / SR) * np.exp(-t * 27)
    x += 0.35 * _faixa(_ruido(dur, 81 + variante), 2500, 8000) * np.exp(-t * 260)
    x *= np.minimum(1.0, t / 0.0015) * np.minimum(1.0, (dur - t) / 0.02)
    return _encorpar(np.stack([x, x], axis=1), 5)


def bip(dur, tom=1000.0):
    """O apito que cobre o palavrão."""
    t = _tempo(max(0.06, dur))
    x = np.sin(2 * math.pi * tom * t) * np.minimum(1.0, t / 0.006) * np.minimum(1.0, (t[-1] - t) / 0.006)
    return _norma(np.stack([x, x], axis=1))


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
