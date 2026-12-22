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

from .. import config, ffmpeg, sintese, timeline, transcricao, webcam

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


def _whisper(ctx, wav, idioma, arquivo=None, janelas=None, agente=AGENTE):
    """(palavras, idioma) pelo faster-whisper, com o tempo de cada palavra, publicado trecho a trecho.

    ``janelas`` [(ini, fim)]: só essas partes do som (padrão: tudo). ``arquivo`` é o vídeo de onde o som saiu:
    o que já foi ouvido dele fica guardado e não é ouvido de novo.
    """
    import wave
    nome = ctx.projeto.get("whisper_modelo") or config.env("WHISPER_MODEL", "small")
    if not janelas:
        with wave.open(str(wav), "rb") as w:
            janelas = [(0.0, w.getnframes() / w.getframerate())]
    try:
        guardado = transcricao.Guardado(arquivo, nome, idioma) if arquivo else None
    except OSError:
        guardado = None
    if not guardado or not all(guardado.achar(*j) for j in janelas):
        ctx.log(f"Carregando o Whisper ({nome}). Na primeira vez ele baixa o modelo, aguarde.", agente=agente)
        transcricao.modelo(nome)
    palavras, idioma, prontas = transcricao.ouvir_janelas(
        wav, janelas, idioma, nome, guardado,
        ao_ouvir=lambda ws, ate: ctx.ev("palavras", agente, palavras=ws, ate=ate), checar=ctx.checar)
    if prontas:
        ctx.log("Este vídeo já tinha sido ouvido: usando a transcrição guardada.", "ok", agente)
    return palavras, idioma


def _releitura(ctx, wav, entrada, ini, fim, palavras, idioma):
    """O corte ouvido de novo pelo modelo mais preciso (legenda melhor), ou None. Nunca trava a edição."""
    p = ctx.projeto
    if not p.get("trecho") or not p.get("releitura", True) or not palavras or str(p.get("whisper_modelo")).startswith("large"):
        return None
    ctx.tarefa(AGENTE, "Ouvindo o corte de novo, com mais cuidado")
    try:
        novas = transcricao.reler(wav, idioma, palavras, entrada, (round(ini, 3), round(fim, 3)), checar=ctx.checar)
    except (RuntimeError, OSError, ValueError, MemoryError) as e:
        ctx.log(f"A releitura não deu certo ({str(e)[:80]}). Sigo com a primeira transcrição.", "aviso", AGENTE)
        return None
    if novas:
        ctx.log(f"Corte ouvido de novo com o modelo mais preciso: {len(novas)} palavras para a legenda.", "ok", AGENTE)
    livre = transcricao.memoria_livre_gb()
    if livre is not None and livre < 5:
        transcricao.esvaziar()                        # PC com pouca memória: ela faz falta no render
    return novas


# O que o navegador toca sozinho. Fora disto (.mkv, .avi, H.265…) a prévia precisa de uma cópia leve.
NAVEGADOR = {".mp4", ".m4v", ".mov", ".webm"}, {"h264", "vp8", "vp9", "av1"}


def _para_a_previa(ctx, entrada, info, ini):
    """(endereço, segundo em que o trecho começa) do vídeo que a prévia da tela toca.

    O navegador toca o arquivo original no ponto certo: não gasta tempo com cópia. Só o que ele não sabe
    abrir (ou o que está fora da pasta do programa) ganha uma cópia leve de 720p.
    """
    dentro = entrada.resolve().is_relative_to(config.RAIZ.resolve())
    if dentro and entrada.suffix.lower() in NAVEGADOR[0] and info["codec"] in NAVEGADOR[1]:
        return ctx.url(entrada), ini
    if info["duracao"] > 900:
        ctx.log("O navegador não toca este formato: a prévia fica sem imagem, mas o vídeo final sai normal.", "aviso", AGENTE)
        return (ctx.url(entrada), ini) if dentro else (None, 0.0)
    ctx.tarefa(AGENTE, "Fazendo uma cópia leve para a prévia")
    leve = ctx.caminho("previa.mp4")
    ffmpeg.rodar(["-ss", f"{ini:.3f}", "-t", f"{info['duracao']:.3f}", "-i", entrada, "-map", "0:v:0", "-map", "0:a:0?",
                  "-vf", f"fps={config.FPS}:start_time=0,scale=-2:'min(720,ih)':flags=fast_bilinear", "-c:v", "libx264", "-preset", "ultrafast",
                  "-crf", "26", "-g", "30", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ac", "2",
                  "-movflags", "+faststart", leve])
    return ctx.url(leve), 0.0


def executar(ctx):
    p = ctx.projeto
    entrada = _caminho(p["entrada"])
    if not entrada.exists():
        raise FileNotFoundError(f"Coloque o vídeo em {p['entrada']} (ou rode a demonstração).")
    info = ffmpeg.info(entrada)
    if not info["tem_video"]:
        raise ValueError("O arquivo de entrada não tem vídeo.")
    # um corte do vídeo longo é só um pedaço do arquivo original: daqui para a frente o tempo 0 é o começo dele
    ini, fim = p.get("trecho") or (0.0, info["duracao"])
    ini, fim = max(0.0, float(ini)), min(info["duracao"], float(fim))
    info["duracao"] = round(fim - ini, 3)
    url, desloca = _para_a_previa(ctx, entrada, info, ini)
    st = entrada.stat()
    fonte = {**info, "caminho": str(entrada), "url": url, "deslocamento": round(desloca, 3), "nome": entrada.name,
             "inicio": round(ini, 3), "assinatura": [st.st_size, int(st.st_mtime)]}
    ctx.tl = timeline.novo_timeline(p, fonte)
    ctx.ev("fonte", AGENTE, fonte=fonte)
    ctx.cartao(AGENTE, "bruto", "Material bruto")
    thumb = ctx.caminho("miniaturas", "bruto.jpg")
    ffmpeg.extrair_quadro(entrada, ini + min(2.0, info["duracao"] / 3), thumb, 360, exato=False)
    ctx.item(AGENTE, "bruto", id="principal", label=entrada.name, thumb=ctx.url(thumb),
             detalhe=f"{info['largura']}×{info['altura']} · {info['duracao']:.0f} s")
    ctx.log(f"Vídeo bruto: {entrada.name}, {info['largura']}x{info['altura']}, {info['duracao']:.1f} s.", agente=AGENTE)

    ctx.tarefa(AGENTE, "Extraindo o áudio")
    wav = ctx.caminho("audio16k.wav")
    if info["tem_audio"]:
        ffmpeg.extrair_som(entrada, wav, 16000, 1, ini, info["duracao"])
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
        melhores = _releitura(ctx, wav, entrada, ini, fim, palavras, idioma)
        if melhores:
            palavras, origem = melhores, f"faster-whisper ({transcricao.RELER})"
        for i in range(0, len(palavras), 6):
            ctx.ev("palavras", AGENTE, palavras=palavras[i:i + 6], ate=palavras[min(len(palavras), i + 6) - 1]["f"])
    elif srt:
        palavras, origem = _srt(srt), f"legenda {srt.name}"
        for i in range(0, len(palavras), 8):
            ctx.ev("palavras", AGENTE, palavras=palavras[i:i + 8], ate=palavras[min(len(palavras), i + 8) - 1]["f"])
    elif info["tem_audio"]:
        try:
            palavras, idioma = _whisper(ctx, wav, p.get("idioma"), None if p.get("trecho") else entrada)
            origem = f"faster-whisper ({p.get('whisper_modelo') or config.env('WHISPER_MODEL', 'small')})"
        except ImportError:
            ctx.log("Transcrição indisponível: instale o faster-whisper (pip install -r requirements-ia.txt). "
                    "O vídeo será cortado pelos silêncios, sem legendas.", "aviso", AGENTE)
    ctx.tl["transcricao"].update({"palavras": palavras, "origem": origem, "idioma": idioma})
    if palavras:
        ctx.log(f"{len(palavras)} palavras transcritas ({origem}).", "ok", AGENTE)

    ap = p.get("apresentador", {})
    rosto, cam = ap.get("rosto"), ap.get("webcam")
    fmt = ap.get("layout") or webcam.formato(info["largura"], info["altura"], rosto)
    if not rosto:
        ctx.tarefa(AGENTE, "Achando o rosto e a webcam")
        rosto, cam, fmt = webcam.analisar(entrada, info["duracao"], info["largura"], info["altura"], ini)
        if fmt == "live":
            ctx.log("Vídeo de live: a webcam vai em cima, " + ("recortada na borda dela" if cam else
                    "num recorte justo no rosto") + ", e a tela embaixo.", "ok", AGENTE)
        elif rosto:
            ctx.log("Rosto do apresentador encontrado: o enquadramento 9:16 segue ele.", "ok", AGENTE)
    rosto = rosto or [0.4, 0.18, 0.2, 0.36]
    live = webcam.layout_live(info["largura"], info["altura"], rosto, cam, config.LARGURA, config.ALTURA) \
        if fmt == "live" else None
    ctx.tl["apresentador"].update({"rosto": rosto, "webcam": cam, "layout": fmt, "live": live})
    ctx.cartao(AGENTE, "transcricao", "Transcrição ao vivo", estado="fechar")
    return f"{len(palavras)} palavras · {fala_s:.0f} s de fala"
