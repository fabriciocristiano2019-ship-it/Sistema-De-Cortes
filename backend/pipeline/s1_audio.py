"""Etapa 1 · F.R.I.D.A.Y. · Análise de áudio e transcrição.

Lê o vídeo bruto, desenha a onda do áudio, acha onde há fala e transcreve
cada palavra com o seu tempo (faster-whisper). Sem o Whisper, usa uma legenda
ao lado do vídeo (.srt/.vtt) ou, pelo menos, as regiões de fala, para o corte
dos silêncios continuar funcionando.
"""
import json
import re
from pathlib import Path

import numpy as np

from .. import config, ffmpeg, sintese, timeline

AGENTE = "friday"


def _caminho(rel):
    p = Path(rel)
    return p if p.is_absolute() else config.RAIZ / p


def regioes_de_fala(sinal, sr, janela=0.02, juntar=0.25, minimo=0.12):
    """[(ini, fim)] em segundos onde o áudio fica claramente acima do ruído de fundo."""
    n = int(sr * janela)
    if sinal.size < n * 4:
        return [(0.0, sinal.size / sr)] if sinal.size else []
    quadros = sinal[: sinal.size // n * n].reshape(-1, n)
    db = 20 * np.log10(np.sqrt(np.mean(quadros ** 2, axis=1)) + 1e-9)
    piso, topo = np.percentile(db, 10), np.percentile(db, 97)
    limiar = piso + max(8.0, 0.32 * (topo - piso))
    fala = db > limiar
    # sobra: mantém 0,15 s depois de cada quadro alto para não cortar o fim das palavras
    resto = int(0.15 / janela)
    viva = np.zeros_like(fala)
    contador = 0
    for i, f in enumerate(fala):
        contador = resto if f else max(0, contador - 1)
        viva[i] = f or contador > 0
    regioes, ini = [], None
    for i, v in enumerate(viva):
        if v and ini is None:
            ini = i
        elif not v and ini is not None:
            regioes.append([ini * janela, i * janela])
            ini = None
    if ini is not None:
        regioes.append([ini * janela, len(viva) * janela])
    juntas = []
    for a, b in regioes:
        if juntas and a - juntas[-1][1] < juntar:
            juntas[-1][1] = b
        else:
            juntas.append([a, b])
    return [(round(a, 3), round(b, 3)) for a, b in juntas if b - a >= minimo]


def _srt(caminho):
    """Palavras de um .srt/.vtt: as palavras de cada legenda espalhadas pelo tempo dela."""
    txt = caminho.read_text(encoding="utf-8", errors="replace")
    padrao = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)\s*\n(.+?)(?:\n\s*\n|\Z)", re.S)
    palavras = []
    for m in padrao.finditer(txt):
        g = [int(x) for x in m.groups()[:8]]
        ini = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        fim = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        texto = re.sub(r"<[^>]+>", "", m.group(9)).replace("\n", " ")
        palavras += timeline.redistribuir_palavras(texto, ini, fim)
    return palavras


def _whisper(ctx, wav, idioma):
    """faster-whisper com o tempo de cada palavra, publicado trecho a trecho."""
    from faster_whisper import WhisperModel   # dependência opcional (requirements-ia.txt)
    modelo = ctx.projeto.get("whisper_modelo") or config.env("WHISPER_MODEL", "small")
    device = config.env("WHISPER_DEVICE", "auto")
    compute = config.env("WHISPER_COMPUTE", "int8")
    ctx.log(f"Carregando o Whisper ({modelo}). Na primeira vez ele baixa o modelo, aguarde.", agente=AGENTE)
    model = WhisperModel(modelo, device=device, compute_type=compute)
    audio, _ = sintese.ler_wav_mono(wav)          # entra como array: sem surpresas na leitura pelo PyAV
    segmentos, info = model.transcribe(audio, language=idioma or None, word_timestamps=True,
                                       vad_filter=True, beam_size=1)
    ctx.log(f"Idioma detectado: {info.language} (confiança {info.language_probability:.2f}).", agente=AGENTE)
    palavras = []
    for seg in segmentos:
        ctx.checar()
        novas = [{"p": w.word.strip(), "i": round(float(w.start), 3), "f": round(float(w.end), 3)}
                 for w in (seg.words or []) if w.word.strip()]
        palavras += novas
        if novas:
            ctx.ev("palavras", AGENTE, palavras=novas, ate=round(float(seg.end), 2))
    return palavras, info.language


def _rosto(entrada, dur):
    """Caixa mediana do rosto (normalizada) em alguns quadros, se o OpenCV estiver instalado."""
    try:
        import cv2
    except ImportError:
        return None
    if not hasattr(cv2, "CascadeClassifier") or not hasattr(cv2, "data"):
        return None                     # o OpenCV 5 tirou o detector de rosto clássico
    cap = cv2.VideoCapture(str(entrada))
    if not cap.isOpened():
        return None
    cascata = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    caixas = []
    for k in range(1, 10):
        cap.set(cv2.CAP_PROP_POS_MSEC, dur * k / 10 * 1000)
        ok, quadro = cap.read()
        if not ok:
            continue
        h, w = quadro.shape[:2]
        cinza = cv2.cvtColor(quadro, cv2.COLOR_BGR2GRAY)
        achados = cascata.detectMultiScale(cinza, 1.1, 6, minSize=(max(40, w // 20), max(40, w // 20)))
        if len(achados):
            x, y, fw, fh = max(achados, key=lambda r: r[2] * r[3])
            caixas.append((x / w, y / h, fw / w, fh / h))
    cap.release()
    if not caixas:
        return None
    return [round(float(np.median([c[i] for c in caixas])), 4) for i in range(4)]


def executar(ctx):
    p = ctx.projeto
    entrada = _caminho(p["entrada"])
    if not entrada.exists():
        raise FileNotFoundError(f"Coloque o vídeo em {p['entrada']} (ou rode a demonstração).")
    info = ffmpeg.info(entrada)
    if not info["tem_video"]:
        raise ValueError("O arquivo de entrada não tem vídeo.")
    fonte = {**info, "caminho": str(entrada), "url": ctx.url(entrada), "nome": entrada.name}
    ctx.tl = timeline.novo_timeline(p, fonte)
    ctx.ev("fonte", AGENTE, fonte=fonte)
    ctx.cartao(AGENTE, "bruto", "Material bruto")
    thumb = ctx.caminho("miniaturas", "bruto.jpg")
    ffmpeg.extrair_quadro(entrada, min(2.0, info["duracao"] / 3), thumb, 360)
    ctx.item(AGENTE, "bruto", id="principal", label=entrada.name, thumb=ctx.url(thumb),
             detalhe=f"{info['largura']}×{info['altura']} · {info['duracao']:.0f} s")
    ctx.log(f"Vídeo bruto: {entrada.name}, {info['largura']}x{info['altura']}, {info['duracao']:.1f} s.", agente=AGENTE)

    ctx.tarefa(AGENTE, "Extraindo o áudio")
    wav = ctx.caminho("audio16k.wav")
    if info["tem_audio"]:
        ffmpeg.rodar(["-i", entrada, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav])
        sinal, sr = sintese.ler_wav_mono(wav)
    else:
        sr = 16000
        sinal = np.zeros(int(info["duracao"] * sr), dtype=np.float32)
        sintese.salvar_wav(wav, sinal, sr)
        ctx.log("O vídeo não tem áudio: sem transcrição e sem cortes de silêncio.", "aviso", AGENTE)
    barras = int(min(6000, max(400, info["duracao"] * 25)))
    ctx.tl["ondas"]["voz"] = {"picos": sintese.picos(sinal, barras), "duracao": info["duracao"]}
    ctx.ev("onda", AGENTE, faixa="voz", **ctx.tl["ondas"]["voz"])

    ctx.tarefa(AGENTE, "Procurando onde há fala")
    regioes = regioes_de_fala(sinal, sr) if info["tem_audio"] else [(0.0, info["duracao"])]
    ctx.tl["transcricao"]["regioes_fala"] = regioes
    fala_s = sum(b - a for a, b in regioes)
    ctx.log(f"Fala em {len(regioes)} trechos ({fala_s:.1f} s de {info['duracao']:.1f} s).", agente=AGENTE)

    ctx.tarefa(AGENTE, "Transcrevendo cada palavra")
    ctx.cartao(AGENTE, "transcricao", "Transcrição ao vivo")
    palavras, origem, idioma = [], None, p.get("idioma") or "pt"
    srt = next((entrada.with_suffix(s) for s in (".srt", ".vtt") if entrada.with_suffix(s).exists()), None)
    if p.get("transcricao") and _caminho(p["transcricao"]).exists():
        dados = json.loads(_caminho(p["transcricao"]).read_text(encoding="utf-8"))
        palavras, origem = dados["palavras"], dados.get("origem", "roteiro da demonstração")
        idioma = dados.get("idioma", idioma)
        for i in range(0, len(palavras), 6):
            ctx.ev("palavras", AGENTE, palavras=palavras[i:i + 6], ate=palavras[min(len(palavras), i + 6) - 1]["f"])
    elif srt:
        palavras, origem = _srt(srt), f"legenda {srt.name}"
        for i in range(0, len(palavras), 8):
            ctx.ev("palavras", AGENTE, palavras=palavras[i:i + 8], ate=palavras[min(len(palavras), i + 8) - 1]["f"])
    elif info["tem_audio"]:
        try:
            palavras, idioma = _whisper(ctx, wav, p.get("idioma"))
            origem = f"faster-whisper ({p.get('whisper_modelo') or config.env('WHISPER_MODEL', 'small')})"
        except ImportError:
            ctx.log("Transcrição indisponível: instale o faster-whisper (pip install -r requirements-ia.txt). "
                    "O vídeo será cortado pelos silêncios, sem legendas.", "aviso", AGENTE)
    ctx.tl["transcricao"].update({"palavras": palavras, "origem": origem, "idioma": idioma})
    if palavras:
        ctx.log(f"{len(palavras)} palavras transcritas ({origem}).", "ok", AGENTE)

    rosto = p.get("apresentador", {}).get("rosto")
    if not rosto:
        ctx.tarefa(AGENTE, "Achando o rosto do apresentador")
        rosto = _rosto(entrada, info["duracao"])
        if rosto:
            ctx.log("Rosto do apresentador encontrado: o enquadramento 9:16 segue ele.", "ok", AGENTE)
    ctx.tl["apresentador"]["rosto"] = rosto or [0.4, 0.18, 0.2, 0.36]
    ctx.cartao(AGENTE, "transcricao", "Transcrição ao vivo", estado="fechar")
    return f"{len(palavras)} palavras · {fala_s:.0f} s de fala"
