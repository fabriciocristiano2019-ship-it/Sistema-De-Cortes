"""Ouvir o vídeo: faster-whisper em lote, só onde interessa, e guardando o que já foi ouvido.

* **Em lote**: vários pedaços da fala ao mesmo tempo. No teste com live de jogo acertou mais palavras
  do que o jeito antigo, no mesmo tempo ou menos. PC com pouca memória livre vai de um pedaço por vez.
* **Só onde interessa**: num vídeo longo, o mapa de ação (``cortes.mapa_de_acao``) já diz onde está o
  tiroteio. O Whisper ouve essas partes (``janelas``), e não as 2 horas inteiras.
* **Guardado**: o que foi ouvido fica em data/_transcricoes/, pela assinatura do conteúdo do arquivo.
  Editar o mesmo vídeo de novo (mais cortes, outra duração) não ouve de novo.
* **Releitura**: o trecho escolhido para virar corte é ouvido outra vez por um modelo maior (``RELER``),
  e a legenda sai mais certa. Só com o modelo já baixado, memória sobrando e num PC que dê conta.
"""
import hashlib
import os
import shutil
import threading
import time

import numpy as np

from . import config, sintese, timeline

_carregado = {}            # o último modelo usado fica na memória: recarregar custava segundos a cada corte
GUARDAR_DIAS = 60
MEMORIA_LOTE = 4.0         # GB livres para ouvir 8 pedaços por vez


def memoria_livre_gb():
    """Memória livre do computador, ou None se não der para saber."""
    try:
        if os.name == "nt":
            import ctypes

            class Estado(ctypes.Structure):
                _fields_ = [("tamanho", ctypes.c_ulong), ("uso", ctypes.c_ulong)] + [
                    (n, ctypes.c_ulonglong) for n in ("total", "livre", "pag_total", "pag_livre", "virt_total", "virt_livre", "ext")]

            e = Estado()
            e.tamanho = ctypes.sizeof(e)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(e))
            return e.livre / 1e9
        with open("/proc/meminfo", encoding="utf-8") as f:
            return next(int(ln.split()[1]) for ln in f if ln.startswith("MemAvailable")) / 1e6
    except (OSError, AttributeError, StopIteration, ValueError):
        return None


def modelo(nome):
    """O Whisper carregado (um por vez na memória)."""
    from faster_whisper import WhisperModel   # dependência opcional (requirements.txt)
    device, compute = config.env("WHISPER_DEVICE", "auto"), config.env("WHISPER_COMPUTE", "int8")
    chave = (nome, device, compute)
    if chave not in _carregado:
        _carregado.clear()
        _carregado[chave] = WhisperModel(nome, device=device, compute_type=compute)
    return _carregado[chave]


def esvaziar():
    """Solta o modelo da memória (o render precisa dela)."""
    _carregado.clear()


# --------------------------------------------------------------------------- #
# O que já foi ouvido
# --------------------------------------------------------------------------- #
def assinatura(arquivo):
    """Identidade do conteúdo: tamanho e 5 amostras. O nome não serve: todo vídeo enviado vira input/video.mp4."""
    tamanho = os.path.getsize(arquivo)
    h = hashlib.sha256(str(tamanho).encode())
    with open(arquivo, "rb") as f:
        for k in range(5):
            f.seek(max(0, (tamanho - 65536) * k // 4))
            h.update(f.read(65536))
    return h.hexdigest()[:24]


class Guardado:
    """As partes já ouvidas de um vídeo com um modelo: {"janelas": [{ini, fim, idioma, palavras}]}."""

    def __init__(self, arquivo, nome_modelo, idioma):
        self.pasta = config.DATA / "_transcricoes"
        self.arq = self.pasta / f"{assinatura(arquivo)}_{timeline.slug(nome_modelo)}_{idioma or 'auto'}.json"
        lido = timeline.ler_json(self.arq, {})
        self.janelas = lido.get("janelas", []) if isinstance(lido, dict) else []

    def achar(self, ini, fim):
        """A parte já ouvida que cobre [ini, fim] inteiro, ou None."""
        return next((j for j in self.janelas if j["ini"] <= ini + 0.5 and j["fim"] >= fim - 0.5), None)

    def por(self, ini, fim, idioma, palavras):
        self.janelas = [j for j in self.janelas if not (ini <= j["ini"] and j["fim"] <= fim)]
        self.janelas.append({"ini": round(ini, 2), "fim": round(fim, 2), "idioma": idioma, "palavras": palavras})
        try:
            timeline.salvar_json(self.arq, {"janelas": self.janelas})
            for velho in self.pasta.glob("*.json"):
                if time.time() - velho.stat().st_mtime > GUARDAR_DIAS * 86400:
                    velho.unlink(missing_ok=True)
        except OSError:
            pass                              # disco cheio: só não guarda


# --------------------------------------------------------------------------- #
# Ouvir
# --------------------------------------------------------------------------- #
def ouvir(sinal, idioma, nome_modelo, ao_ouvir=None, checar=None, beam=5):
    """(palavras, idioma) de um pedaço de som em 16 kHz. ``ao_ouvir(palavras novas, segundo)`` acompanha ao vivo."""
    from faster_whisper import BatchedInferencePipeline
    w = modelo(nome_modelo)
    livre = memoria_livre_gb()
    comum = {"language": idioma or None, "word_timestamps": True, "vad_filter": True}
    if livre is None or livre >= MEMORIA_LOTE:
        lote = 8 if livre is None or livre >= MEMORIA_LOTE * 1.5 else 4
        trechos, info = BatchedInferencePipeline(w).transcribe(sinal, batch_size=lote, beam_size=beam, **comum)
    else:
        trechos, info = w.transcribe(sinal, beam_size=min(beam, 2), condition_on_previous_text=False, **comum)
    palavras = []
    for seg in trechos:
        if checar:
            checar()
        novas = [{"p": p.word.strip(), "i": round(float(p.start), 3), "f": round(float(p.end), 3)}
                 for p in (seg.words or []) if p.word.strip()]
        palavras += novas
        if novas and ao_ouvir:
            ao_ouvir(novas, round(float(seg.end), 2))
    return palavras, info.language


def ouvir_janelas(wav, janelas, idioma, nome_modelo, guardado=None, ao_ouvir=None, checar=None):
    """(palavras de todas as janelas no tempo do vídeo, idioma, quantas já estavam guardadas)."""
    import wave
    palavras, reaproveitadas = [], 0
    for ini, fim in janelas:
        pronta = guardado.achar(ini, fim) if guardado else None
        if pronta:
            novas = [w for w in pronta["palavras"] if ini - 0.05 <= w["i"] and w["f"] <= fim + 0.05]
            idioma, reaproveitadas = pronta["idioma"], reaproveitadas + 1
            for k in range(0, len(novas), 12):
                if ao_ouvir:
                    ao_ouvir(novas[k:k + 12], novas[min(len(novas), k + 12) - 1]["f"])
            palavras += novas
            continue
        with wave.open(str(wav), "rb") as arq:               # lê só a janela: vídeo de 2 horas não cabe na memória à toa
            sr = arq.getframerate()
            arq.setpos(min(arq.getnframes(), int(ini * sr)))
            sinal = np.frombuffer(arq.readframes(int((fim - ini) * sr)), dtype=np.int16).astype(np.float32) / 32768.0
        if sinal.size < sr // 2:
            continue

        def no_video(lista, inicio=ini):
            return [{"p": w["p"], "i": round(w["i"] + inicio, 3), "f": round(w["f"] + inicio, 3)} for w in lista]

        novas, idioma = ouvir(sinal, idioma, nome_modelo,
                              (lambda ws, ate, d=ini: ao_ouvir(no_video(ws, d), ate + d)) if ao_ouvir else None,
                              checar)
        novas = no_video(novas)
        if guardado:
            guardado.por(ini, fim, idioma, novas)
        palavras += novas
    return palavras, idioma, reaproveitadas


RELER = "large-v3-turbo"        # ~1,6 GB baixados uma vez
RELER_MEMORIA = 4.0            # GB livres
_reler = {"baixando": None, "lento": False}


def baixado(nome):
    """True se o modelo já está neste computador."""
    try:
        from faster_whisper import download_model
        download_model(nome, local_files_only=True)
        return True
    except Exception:  # noqa: BLE001 - sem o pacote ou sem o modelo: não dá para usar agora
        return False


def baixar_por_tras(nome=RELER):
    """Baixa o modelo sem segurar a edição: os cortes seguem com a primeira leitura até ele chegar."""
    if _reler["baixando"] or baixado(nome):
        return False
    if shutil.disk_usage(config.RAIZ).free < 6e9:
        return False

    def baixar():
        try:
            from faster_whisper import download_model
            download_model(nome)
        except Exception:  # noqa: BLE001 - sem internet: tenta na próxima vez que o programa abrir
            pass

    _reler["baixando"] = threading.Thread(target=baixar, daemon=True)
    _reler["baixando"].start()
    return True


def preencher(novas, antes, buraco=2.5):
    """Onde a segunda leitura pulou uma frase inteira, ficam as palavras da primeira: melhor do que fala sem legenda."""
    marcas = [0.0] + [t for w in novas for t in (w["i"], w["f"])] + [float("inf")]
    faltam = []
    for a, b in zip(marcas[::2], marcas[1::2]):
        if b - a >= buraco:
            dentro = [w for w in antes if w["i"] >= a + 0.05 and w["f"] <= b - 0.05]
            faltam += dentro if len(dentro) >= 3 else []
    return sorted(novas + faltam, key=lambda w: w["i"])


def reler(wav, idioma, antes, arquivo=None, trecho=None, ao_ouvir=None, checar=None):
    """As palavras do corte ouvidas de novo pelo modelo maior, ou None para ficar com as de ``antes``.

    ``arquivo`` e ``trecho`` (no vídeo original) servem para guardar: refazer o mesmo corte não ouve de novo.
    """
    livre = memoria_livre_gb()
    if _reler["lento"] or (livre is not None and livre < RELER_MEMORIA and not _carregado) or not baixado(RELER):
        return None
    guardado = Guardado(arquivo, RELER, idioma) if arquivo and trecho else None
    pronta = guardado.achar(*trecho) if guardado else None
    if pronta and abs(pronta["ini"] - trecho[0]) < 0.02 and abs(pronta["fim"] - trecho[1]) < 0.02:
        novas = pronta["palavras"]
    else:
        sinal, sr = sintese.ler_wav_mono(wav)
        modelo(RELER)
        t0 = time.time()
        novas, _ = ouvir(sinal, idioma, RELER, ao_ouvir, checar)
        _reler["lento"] = time.time() - t0 > max(20.0, sinal.size / sr)      # mais lento que a fala: pula nos próximos
        if guardado:
            guardado.por(*trecho, idioma, novas)
    if len(novas) < 0.6 * len(antes):                # perdeu muita fala: a primeira leitura é mais confiável
        return None
    return preencher(novas, antes)


def janelas_para_ouvir(mapa, n, alvo, total, folga=5.0, reac=None):
    """As partes do vídeo longo que valem a pena ouvir: as de mais ação, umas ``folga`` vezes o que vai ser usado.

    ``reac`` é o mapa das reações (``reacao.py``): metade do que é ouvido vem dele. A risada dura poucos segundos e
    perderia sempre de um tiroteio comprido na média.
    Cada parte tem 3 vezes a duração do corte, para a fala antes e depois da ação entrar também.
    Vídeo curto (até 10 minutos), ou que precisaria de quase tudo, é ouvido inteiro.
    """
    precisa = n * alvo * folga
    if not mapa or total <= max(600.0, precisa * 1.4):
        return [(0.0, float(total))]
    tam = max(60, int(alvo * 3))
    inicios = np.arange(0, max(1, len(mapa) - tam + 1), 5)

    def ordem(m):
        soma = np.concatenate([[0.0], np.cumsum(m)])
        notas = (soma[np.minimum(inicios + tam, len(m))] - soma[np.minimum(inicios, len(m))]) / tam
        return [k for k in np.argsort(-notas, kind="stable") if notas[k] > 0 or m is mapa]

    filas = [ordem(mapa)]
    if reac and max(reac) >= 0.5:
        filas.append(ordem(np.where(np.asarray(reac) >= 0.5, reac, 0.0)))
    escolhidas, somado = [], 0.0
    livres = lambda f: next((k for k in f if not any(inicios[k] < y and inicios[k] + tam > x for x, y in escolhidas)), None)  # noqa: E731
    vez = 0
    while filas:
        fila = filas[vez % len(filas)]
        k = livres(fila)
        if k is None:
            filas.remove(fila)
            continue
        vez += 1
        a = int(inicios[k])
        escolhidas.append((a, a + tam))
        somado += tam
        if somado >= precisa:
            break
    juntas = []
    for a, b in sorted(escolhidas):
        if juntas and a - juntas[-1][1] <= 15:
            juntas[-1][1] = b
        else:
            juntas.append([a, b])
    return [(float(a), float(min(total, b))) for a, b in juntas]
