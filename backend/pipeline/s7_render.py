"""Etapa 7 · H.E.R.B.I.E. · Renderização final (1080x1920, 30 fps, -14 LUFS).

O som é montado antes, numa passada só de áudio (``mixar``, com a mesa de som de
backend/sonoplastia.py). Depois, duas passadas do FFmpeg guiadas pelo timeline.json:

1. Tira os silêncios do vídeo bruto (``select`` exato no quadro), mantendo
   a resolução original.
2. Monta o vídeo vertical: apresentador enquadrado no rosto, zooms, cenas em
   tela cheia com o apresentador num cartão arredondado, cada legenda / selo /
   carimbo / título desenhado pelo Pillow como sobreposição no tempo certo, a
   barra de progresso e o som pronto.

A cada algumas centenas de milissegundos avisa o sistema: "quadro X de Y".
"""
import time

import numpy as np
from PIL import Image

from .. import config, entrega, ffmpeg, graficos, postagem, sonoplastia, timeline, webcam
from ..estilos import CORES, LAYOUT

AGENTE = "herbie"
W, H, FPS = config.LARGURA, config.ALTURA, config.FPS
QUALIDADE = {"rapida": ("veryfast", "22"), "alta": ("medium", "18")}


def q(t):
    return round(round(float(t) * FPS) / FPS, 4)


def _par(x):
    return max(2, int(round(x / 2)) * 2)


def enquadrar(sw, sh, rosto):
    """Recorte (l, a, x, y) do bruto que vira o quadro 9:16 inteiro, centrado no rosto."""
    fx = (rosto[0] + rosto[2] / 2) * sw
    fy = (rosto[1] + rosto[3] / 2) * sh
    if sw / sh > 9 / 16:
        ch = _par(sh)
        cw = _par(min(sw, sh * 9 / 16))
        cx = min(max(0, fx - cw / 2), sw - cw)
        cy = 0
    else:
        cw = _par(sw)
        ch = _par(min(sh, sw * 16 / 9))
        cy = min(max(0, fy - ch * 0.42), sh - ch)
        cx = 0
    return cw, ch, _par(cx) if cx > 1 else 0, _par(cy) if cy > 1 else 0


def recorte_pip(sw, sh, rosto, cam=None):
    """Recorte do bruto mostrado no cartão do apresentador: só a webcam (ou o rosto), sem o fundo em volta."""
    p = LAYOUT["pip"]
    cx, cy, cl, ca = webcam.caixa_webcam(rosto, cam)
    foco = ((rosto[0] + rosto[2] / 2) * sw, (rosto[1] + rosto[3] / 2) * sh)
    x, y, l, a = webcam.dentro((cx * sw, cy * sh, cl * sw, ca * sh), (p["w"] * W) / (p["h"] * H), foco)
    return _par(l), _par(a), _par(x) if x > 1 else 0, _par(y) if y > 1 else 0


def _recorte(r, sw, sh):
    """Fração [x, y, l, a] do bruto -> (l, a, x, y) em pixels pares para o crop do FFmpeg."""
    l, a = _par(r[2] * sw), _par(r[3] * sh)
    x, y = min(_par(r[0] * sw), sw - l), min(_par(r[1] * sh), sh - a)
    return l, a, max(0, x), max(0, y)


# --------------------------------------------------------------------------- #
# Estados de sobreposição: tudo o que é desenhado por cima, como uma sequência de PNGs no tempo
# --------------------------------------------------------------------------- #
def elementos(tl):
    """[(ini, fim, z, chave)] de tudo o que é desenhado sobre o vídeo."""
    el = []
    um = 1 / FPS
    for c in timeline.faixa(tl, "legendas")["clipes"]:
        ws = c.get("palavras") or []
        if not ws:
            el.append((c["inicio"], c["fim"], 3, ("leg", c["id"], -1, 1.0)))
            continue
        for j, w in enumerate(ws):
            ini = c["inicio"] if j == 0 else w["i"]
            fim = ws[j + 1]["i"] if j + 1 < len(ws) else c["fim"]
            if fim <= ini:
                continue
            if j == 0:                                     # surge
                el.append((ini, min(fim, ini + um), 3, ("leg", c["id"], j, 1.14)))
                el.append((ini + um, min(fim, ini + 2 * um), 3, ("leg", c["id"], j, 1.06)))
                ini += 2 * um
            if fim > ini:
                el.append((ini, fim, 3, ("leg", c["id"], j, 1.0)))
    for f in timeline.faixa(tl, "destaques")["clipes"]:
        a, b = f["inicio"], f["fim"]
        if f["tipo"] == "selo":
            for k, e in enumerate((1.25, 1.1)):
                el.append((a + k * um, a + (k + 1) * um, 5, ("selo", f["id"], e)))
            el.append((a + 2 * um, b, 5, ("selo", f["id"], 1.0)))
        elif f["tipo"] == "carimbo":
            for k, e in enumerate((1.45, 1.18)):
                el.append((a + k * um, a + (k + 1) * um, 6, ("carimbo", f["id"], e)))
            el.append((a + 2 * um, b, 6, ("carimbo", f["id"], 1.0)))
        elif f["tipo"] in ("titulo", "gancho"):              # já nasce na tela: o primeiro quadro é a capa do vídeo
            el.append((a, b, 4, ("titulo", f["id"])))
        elif f["tipo"] == "flash":
            for k, alfa in enumerate((0.85, 0.5, 0.2)):
                el.append((a + k * um, a + (k + 1) * um, 9, ("flash", alfa)))
    for a, b in timeline.janelas_de_cena(tl):
        el.append((a, b, 1, ("pip",)))
    return [(q(a), q(b), z, k) for a, b, z, k in el if q(b) > q(a)]


def estados(el, dur):
    """Junta os elementos em estados seguidos: [(ini, fim, (chaves...))]."""
    marcas = sorted({0.0, q(dur)} | {a for a, _, _, _ in el} | {b for _, b, _, _ in el})
    marcas = [m for m in marcas if 0 <= m <= q(dur)]
    out = []
    for a, b in zip(marcas, marcas[1:]):
        ativos = tuple(k for _, k in sorted((z, k) for ini, fim, z, k in el if ini <= a < fim))
        if out and out[-1][2] == ativos:
            out[-1] = (out[-1][0], b, ativos)
        else:
            out.append((a, b, ativos))
    return out


def desenhar_estado(tl, chaves, indice):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    estilo = tl["estilo"]
    for k in chaves:
        if k[0] == "leg":
            c = indice["leg"][k[1]]
            palavras = [w["p"] for w in c.get("palavras", [])] or c["texto"].split()
            camada = graficos.legenda(palavras, k[2], estilo.get("legenda", "bloco"), estilo.get("maiusculas", True), k[3])
        elif k[0] == "selo":
            f = indice["fx"][k[1]]
            camada = graficos.selo(f.get("texto", ""), f.get("cor", "#ffd23f"), escala=k[2])
        elif k[0] == "carimbo":
            f = indice["fx"][k[1]]
            camada = graficos.carimbo(f.get("texto", ""), escala=k[2])
        elif k[0] == "titulo":
            f = indice["fx"][k[1]]
            camada = graficos.titulo(f.get("texto", "").split("\n"), f.get("destaque"),
                                     escala=f.get("escala", 1.0), y=f.get("y"))
        elif k[0] == "pip":
            camada = graficos.moldura_pip()
        elif k[0] == "flash":
            camada = graficos.flash(k[1])
        else:
            continue
        img.alpha_composite(camada)
    return img


def gerar_sobreposicoes(ctx, tl, pasta):
    """Grava os PNGs de sobreposição e o ffconcat que toca cada um no tempo."""
    pasta.mkdir(parents=True, exist_ok=True)
    for velho in pasta.glob("*.png"):
        velho.unlink()
    indice = {"leg": {c["id"]: c for c in timeline.faixa(tl, "legendas")["clipes"]},
              "fx": {f["id"]: f for f in timeline.faixa(tl, "destaques")["clipes"]}}
    sts = estados(elementos(tl), tl["projeto"]["duracao"])
    arquivos, linhas = {}, ["ffconcat version 1.0"]
    t0 = time.time()
    for n, (a, b, chaves) in enumerate(sts):
        if chaves not in arquivos:
            nome = f"st_{len(arquivos) + 1:05d}.png"
            desenhar_estado(tl, chaves, indice).save(pasta / nome, compress_level=1)
            arquivos[chaves] = nome
        linhas += [f"file '{arquivos[chaves]}'", f"duration {b - a:.4f}"]
        if time.time() - t0 > 0.5:
            t0 = time.time()
            ctx.ev("render", AGENTE, fase="Desenhando legendas e selos", quadro=n + 1, quadros=len(sts))
    if sts:
        linhas.append(f"file '{arquivos[sts[-1][2]]}'")      # demuxer concat: repete o último
    (pasta / "sobreposicoes.ffconcat").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return pasta / "sobreposicoes.ffconcat", len(arquivos)


# --------------------------------------------------------------------------- #
# Passadas do FFmpeg
# --------------------------------------------------------------------------- #
def _script(ctx, nome, grafo):
    arq = ctx.caminho("render", nome)
    arq.write_text(grafo, encoding="utf-8")
    return arq


def _rodar_grafo(ctx, entradas, grafo_arq, saida_args, total_quadros, fase):
    ultimo = [0.0]

    def progresso(p):
        if time.time() - ultimo[0] < 0.35:
            return
        ultimo[0] = time.time()
        ctx.ev("render", AGENTE, fase=fase, quadro=min(p["frame"], total_quadros), quadros=total_quadros,
               velocidade=p["speed"])

    args = [*entradas, "-filter_complex_script", grafo_arq, *saida_args]
    try:
        ffmpeg.rodar_com_progresso(args, progresso, cancelar=ctx.cancelado)
    except ffmpeg.FFmpegError as e:
        if "filter_complex_script" in str(e) and "nrecognized" in str(e):   # o FFmpeg 8 mudou o nome da opção
            args = [*entradas, "-/filter_complex", grafo_arq, *saida_args]
            ffmpeg.rodar_com_progresso(args, progresso, cancelar=ctx.cancelado)
        else:
            raise


def mixar(ctx, tl):
    """O som final do corte em render/mixagem.wav: jogo e voz sem as pausas, bips, trilha e efeitos."""
    fonte, dur, regioes = tl["fontes"]["principal"], tl["projeto"]["duracao"], tl["cortes"]
    ini, fim = regioes[0][0], regioes[-1][1]
    pasta = ctx.caminho("render", "x").parent
    temporarios = [pasta / n for n in ("som_bruto.pcm", "som_musica.pcm", "som_mesa.f32")]

    def amostras(arq):
        n = arq.stat().st_size // 4
        return np.memmap(arq, dtype="<i2", mode="r", shape=(n, 2)) if n else np.zeros((0, 2), dtype="<i2")

    def mesa(n):                                               # vídeo longo: a mesa fica no disco, não na memória
        if n < sonoplastia.SR * 600:
            return np.zeros((n, 2), dtype=np.float32)
        return np.memmap(temporarios[2], dtype=np.float32, mode="w+", shape=(n, 2))

    ctx.ev("render", AGENTE, fase="Mixando o som", quadro=0, quadros=int(round(dur * FPS)))
    bruto, musica = np.zeros((0, 2), dtype="<i2"), None
    if fonte["tem_audio"]:
        ffmpeg.extrair_som(fonte["caminho"], temporarios[0], sonoplastia.SR, 2, ini, fim - ini + 0.1)
        bruto = amostras(temporarios[0])
    cama = sonoplastia.emendar(bruto, [(a - ini, b - ini) for a, b in regioes], float(tl["audio"].get("voz_db", 0)), mesa)
    if tl["fontes"].get("musica"):
        ffmpeg.extrair_som(tl["fontes"]["musica"]["caminho"], temporarios[1], sonoplastia.SR, 2, 0, dur + 0.1, repetir=True)
        musica = amostras(temporarios[1])
    saida = pasta / "mixagem.wav"
    medidas = sonoplastia.montar(tl, cama, musica, saida)
    del bruto, musica, cama
    for t in temporarios:
        try:
            t.unlink(missing_ok=True)
        except OSError:
            pass                                               # o Windows segura o arquivo: a próxima mixagem reaproveita
    return saida, medidas


def cortar_bruto(ctx, tl):
    """Passada 1: a imagem do vídeo bruto sem os silêncios (resolução original)."""
    fonte = tl["fontes"]["principal"]
    regioes = tl["cortes"]
    expr = "+".join(f"gte(t,{a - 0.004:.4f})*lt(t,{b - 0.004:.4f})" for a, b in regioes)
    dur = tl["projeto"]["duracao"]
    escala = ",scale=-2:2160" if fonte["altura"] > 2160 else ""
    grafo = f"[0:v]setpts=PTS-STARTPTS,fps={FPS}{escala},select='{expr}',setpts=N/{FPS}/TB[v]"
    saida = ctx.caminho("render", "bruto_cortado.mkv")
    _rodar_grafo(ctx, ["-i", fonte["caminho"]], _script(ctx, "corte.txt", grafo),
                 ["-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
                  "-pix_fmt", "yuv420p", saida],
                 int(round(dur * FPS)), "Cortando os silêncios")
    return saida


def _soma(janelas, var="t"):
    return "+".join(f"between({var},{a:.3f},{b:.3f})" for a, b in janelas) or "0"


def compor(ctx, tl, bruto, sobreposicoes, som, saida):
    """Passada 2: o vídeo vertical final, com o som já mixado."""
    fonte = tl["fontes"]["principal"]
    dur = tl["projeto"]["duracao"]
    sw, sh = fonte["largura"], fonte["altura"]
    if sh > 2160:
        sw, sh = int(sw * 2160 / sh), 2160
    rosto = tl["apresentador"].get("rosto") or [0.4, 0.18, 0.2, 0.36]
    cor = CORES.get(tl["estilo"].get("cor", "natural"), CORES["natural"])["ffmpeg"]
    grade = f",{cor}" if cor else ""
    cenas = timeline.faixa(tl, "cenas")["clipes"]
    fx = timeline.faixa(tl, "destaques")["clipes"]

    entradas = ["-i", bruto]
    grafo = []
    n = 1
    live = tl["apresentador"].get("live") if tl["apresentador"].get("layout") == "live" else None
    zooms = [(f["inicio"], f["fim"]) for f in fx if f["tipo"] == "zoom"]
    escala = max([f.get("escala", 1.12) for f in fx if f["tipo"] == "zoom"] or [1.12])
    if live:
        # webcam em cima (só a webcam, recortada na borda dela) e a tela embaixo
        grafo.append("[0:v]setpts=PTS-STARTPTS,split=" + ("3[vc][vt][vp]" if cenas else "2[vc][vt]"))
        chp = _par(live["cam_altura"] * H)
        cw, ch, cx, cy = _recorte(live["cam"], sw, sh)
        grafo.append(f"[vc]crop={cw}:{ch}:{cx}:{cy},scale={W}:{chp}:flags=lanczos,setsar=1{grade}[cam0]")
        cam = "cam0"
        if zooms:                                    # o zoom de ritmo aproxima o rosto, só na webcam
            fy = min(0.6, max(0.3, ((rosto[1] + rosto[3] / 2) * sh - cy) / ch))
            z = f"if(gt({_soma(zooms, 'in_time')},0),{escala},1)"
            grafo.append(f"[cam0]zoompan=z='{z}':x='iw/2-(iw/zoom/2)':"
                         f"y='max(0,min(ih-ih/zoom,{fy:.3f}*ih-ih/zoom/2))':d=1:s={W}x{chp}:fps={FPS}[cam1]")
            cam = "cam1"
        tw, th, tx, ty = _recorte(live["tela"], sw, sh)
        grafo.append(f"[vt]crop={tw}:{th}:{tx}:{ty},scale={W}:{H - chp}:flags=lanczos,setsar=1{grade}[tela]")
        grafo.append(f"[{cam}][tela]vstack=inputs=2,drawbox=x=0:y={chp - 3}:w={W}:h=6:color=black@0.9:t=fill[b0]")
        atual = "b0"
    else:
        grafo.append("[0:v]setpts=PTS-STARTPTS,split=2[vf][vp]" if cenas else "[0:v]setpts=PTS-STARTPTS[vf]")
        cw, ch, cx, cy = enquadrar(sw, sh, rosto)
        grafo.append(f"[vf]crop={cw}:{ch}:{cx}:{cy},scale={W}:{H}:flags=lanczos,setsar=1{grade}[b0]")
        atual = "b0"
        if zooms:
            fy = min(0.6, max(0.25, ((rosto[1] + rosto[3] / 2) * sh - cy) / ch))
            z = f"if(gt({_soma(zooms, 'in_time')},0),{escala},1)"
            grafo.append(f"[{atual}]zoompan=z='{z}':x='iw/2-(iw/zoom/2)':"
                         f"y='max(0,min(ih-ih/zoom,{fy:.3f}*ih-ih/zoom/2))':d=1:s={W}x{H}:fps={FPS}[bz]")
            atual = "bz"
    for j, c in enumerate(cenas):
        d = c["fim"] - c["inicio"]
        m = c["midia"]
        if m["tipo"] == "video":
            entradas += ["-stream_loop", "-1", "-t", f"{d + 0.2:.3f}", "-i", m["caminho"]]
            grafo.append(f"[{n}:v]setpts=PTS-STARTPTS,scale={W}:{H}:force_original_aspect_ratio=increase,"
                         f"crop={W}:{H},setsar=1,fps={FPS}{grade},setpts=PTS-STARTPTS+{c['inicio']:.3f}/TB[s{j}]")
        else:
            entradas += ["-loop", "1", "-framerate", str(FPS), "-t", f"{d + 0.2:.3f}", "-i", m["caminho"]]
            grafo.append(f"[{n}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,"
                         f"zoompan=z='1+0.06*in_time/{d:.3f}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:"
                         f"s={W}x{H}:fps={FPS}{grade},setpts=PTS-STARTPTS+{c['inicio']:.3f}/TB[s{j}]")
        grafo.append(f"[{atual}][s{j}]overlay=0:0:enable='between(t,{c['inicio']:.3f},{c['fim']:.3f})':"
                     f"eof_action=pass[c{j}]")
        atual = f"c{j}"
        n += 1
    if cenas:
        p = LAYOUT["pip"]
        pw, ph = _par(p["w"] * W), _par(p["h"] * H)
        mascara = ctx.caminho("render", "mascara_pip.png")
        graficos.mascara_pip().resize((pw, ph)).save(mascara)
        entradas += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur + 0.5:.3f}", "-i", mascara]
        pcw, pch, pcx, pcy = recorte_pip(sw, sh, rosto, tl["apresentador"].get("webcam"))
        grafo.append(f"[vp]crop={pcw}:{pch}:{pcx}:{pcy},scale={pw}:{ph}:flags=lanczos,setsar=1{grade},format=rgba[pv]")
        grafo.append(f"[{n}:v]format=gray,scale={pw}:{ph}[pm]")
        grafo.append("[pv][pm]alphamerge[pip]")
        janelas = [(c["inicio"], c["fim"]) for c in cenas]
        grafo.append(f"[{atual}][pip]overlay={int(p['x'] * W)}:{int(p['y'] * H)}:enable='{_soma(janelas)}'[cp]")
        atual = "cp"
        n += 1
    entradas += ["-f", "concat", "-safe", "0", "-i", sobreposicoes]
    grafo.append(f"[{n}:v]fps={FPS},format=rgba[ov]")
    grafo.append(f"[{atual}][ov]overlay=0:0:eof_action=pass[co]")
    atual = "co"
    n += 1
    if tl["estilo"].get("barra_progresso", True):
        bh = _par(LAYOUT["barra"]["h"] * H)
        grafo.append(f"color=c=0xffd23f@0.95:s={W}x{bh}:r={FPS}:d={dur + 0.5:.3f}[barra]")
        grafo.append(f"[{atual}][barra]overlay=x='-w+w*t/{dur:.3f}':y=H-h[cb]")
        atual = "cb"
    grafo.append(f"[{atual}]format=yuv420p[vout]")

    entradas += ["-i", som]

    preset, crf = QUALIDADE.get(tl.get("render", {}).get("qualidade") or ctx.projeto.get("render", {}).get("qualidade", "alta"),
                                QUALIDADE["alta"])
    _rodar_grafo(ctx, entradas, _script(ctx, "composicao.txt", ";\n".join(grafo)),
                 ["-map", "[vout]", "-map", f"{n}:a", "-c:v", "libx264", "-preset", preset, "-crf", crf,
                  "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                  "-movflags", "+faststart", "-t", f"{dur:.3f}", saida],
                 int(round(dur * FPS)), "Renderizando")


def executar(ctx):
    tl = ctx.tl
    dur = tl["projeto"]["duracao"]
    if dur <= 0:
        raise ValueError("A linha do tempo está vazia.")
    t0 = time.time()
    ctx.cartao(AGENTE, "render", "Conferência e renderização")
    tl["render"] = {"estado": "renderizando", "saida": None}
    ctx.tarefa(AGENTE, "Desenhando legendas, selos e título")
    sobre, n_png = gerar_sobreposicoes(ctx, tl, ctx.pasta / "render" / "sobreposicoes")
    ctx.log(f"{n_png} quadros de sobreposição desenhados.", "info", AGENTE)
    ctx.tarefa(AGENTE, "Cortando os silêncios do bruto")
    bruto = cortar_bruto(ctx, tl)
    ctx.tarefa(AGENTE, "Mixando o som")
    som, medidas = mixar(ctx, tl)
    ctx.log(f"Som mixado: {medidas['efeitos']} efeitos no lugar, volume final em {tl['audio'].get('alvo_lufs', -14):.0f} LUFS.",
            "info", AGENTE)
    post = tl.get("postagem") or postagem.gerar(tl, ctx.projeto)
    # cada vídeo pronto ganha a sua pasta em output/: o vídeo e o .txt para postar, com o título no nome
    pasta, nome = entrega.preparar(ctx.projeto, post)
    saida = pasta / nome
    ctx.tarefa(AGENTE, "Renderizando o vídeo final")
    compor(ctx, tl, bruto, sobre, som, saida)
    info = ffmpeg.info(saida)
    postagem.salvar(post, saida, tl.get("creditos"))      # o .txt com o mesmo nome do vídeo
    tamanho = saida.stat().st_size / 1e6
    segundos = time.time() - t0
    rel = pasta.relative_to(config.OUTPUT).as_posix()
    tl["render"] = {"estado": "pronto", "saida": str(saida), "url": ctx.url(saida), "tamanho_mb": round(tamanho, 1),
                    "duracao": info["duracao"], "segundos": round(segundos, 1), "postagem": post,
                    "pasta": f"output/{rel}"}
    ctx.ev("render", AGENTE, fase="Pronto", quadro=int(round(dur * FPS)), quadros=int(round(dur * FPS)))
    ctx.ev("render_fim", AGENTE, **tl["render"], nome=nome)
    ctx.log(f"Vídeo pronto: output/{rel}/{nome} ({tamanho:.1f} MB, {info['largura']}x{info['altura']}, "
            f"{info['duracao']:.1f} s) em {segundos:.0f} s.", "ok", AGENTE)
    ctx.log(f"Título para postar: “{post['titulo']}” (na pasta output/{rel}: o vídeo e o .txt com o mesmo nome).",
            "ok", AGENTE)
    ctx.cartao(AGENTE, "render", "Conferência e renderização", estado="fechar")
    ctx.cartao("vision", "conferencia", "Conferência", estado="fechar")
    return f"{nome} · {tamanho:.1f} MB"
