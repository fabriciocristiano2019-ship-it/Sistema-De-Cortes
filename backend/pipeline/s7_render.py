"""Etapa 7 · H.E.R.B.I.E. · Renderização final (1080x1920, 30 fps, -14 LUFS).

O som é montado antes, numa passada só de áudio (``mixar``, com a mesa de som de
backend/sonoplastia.py). Depois, uma passada só do FFmpeg guiada pelo timeline.json:
lê o arquivo original no trecho do corte, tira as pausas (``select`` exato no quadro)
e monta o vídeo vertical: apresentador enquadrado no rosto, zooms, cenas em tela cheia
com o apresentador num cartão arredondado, cada legenda / selo / carimbo / título
desenhado pelo Pillow como sobreposição no tempo certo, a barra de progresso e o som
pronto. Uma codificação só: mais rápido, e a imagem não perde qualidade no caminho.

A cada algumas centenas de milissegundos avisa o sistema: "quadro X de Y".
"""
import os
import time

import numpy as np
from PIL import Image

from .. import acompanhar, codificador, config, entrega, ffmpeg, gosto, graficos, nuvem, postagem, sonoplastia, timeline, webcam
from ..estilos import CORES, LAYOUT

AGENTE = "herbie"
W, H, FPS = config.LARGURA, config.ALTURA, config.FPS

# o AAC do FFmpeg no modo padrão, a 192k, solta estalos nas batidas fortes (medido: até +2 dB num som que ia só até −3 dB).
# Assim, sem os atalhos dele (ruído inventado, estéreo por intensidade e previsão no tempo), não estala e fica bem mais
# perto do original. Custa cerca de 1 MB por minuto.
SOM_FINAL = ["-c:a", "aac", "-aac_coder", "fast", "-aac_pns", "0", "-aac_is", "0", "-aac_tns", "0", "-b:a", "320k"]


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


def desenhar_estado(tl, chaves, indice, recorte=None):
    """O desenho de um estado: a tela inteira, ou só a faixa ``recorte`` = (topo, altura) quando é só legenda."""
    img = Image.new("RGBA", (W, recorte[1] if recorte else H), (0, 0, 0, 0))
    estilo = tl["estilo"]
    for k in chaves:
        if k[0] == "leg":
            c = indice["leg"][k[1]]
            palavras = [w["p"] for w in c.get("palavras", [])] or c["texto"].split()
            camada = graficos.legenda(palavras, k[2], estilo.get("legenda", "bloco"), estilo.get("maiusculas", True), k[3],
                                      recorte=recorte)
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


def _gravar_camada(ctx, pasta, nome, sts, desenhar, feitos, total):
    """PNGs de uma camada (todos do mesmo tamanho) e o ffconcat que toca cada um no tempo."""
    arquivos, linhas = {}, ["ffconcat version 1.0"]
    ultimo = time.time()
    for n, (a, b, chaves) in enumerate(sts):
        if chaves not in arquivos:
            arquivos[chaves] = f"{nome}_{len(arquivos) + 1:05d}.png"
            desenhar(chaves).save(pasta / arquivos[chaves], compress_level=1)
        linhas += [f"file '{arquivos[chaves]}'", f"duration {b - a:.4f}"]
        if time.time() - ultimo > 0.5:
            ultimo = time.time()
            ctx.ev("render", AGENTE, fase="Desenhando legendas e selos", quadro=feitos + n + 1, quadros=total)
    linhas.append(f"file '{arquivos[sts[-1][2]]}'")            # demuxer concat: repete o último
    lista = pasta / f"{nome}.ffconcat"
    lista.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return lista, len(arquivos)


def gerar_sobreposicoes(ctx, tl, pasta):
    """Tudo o que é desenhado por cima, em camadas [(ffconcat, x, y)], e quantos PNGs saíram.

    As legendas mudam a cada palavra, mas só na faixa do rodapé: ganham uma camada só delas, com a altura da
    faixa. O resto (gancho, título, selo, moldura, flash) aparece pouco: outra camada, aparada no que tem desenho.
    """
    pasta.mkdir(parents=True, exist_ok=True)
    for velho in [*pasta.glob("*.png"), *pasta.glob("*.ffconcat")]:
        velho.unlink()
    indice = {"leg": {c["id"]: c for c in timeline.faixa(tl, "legendas")["clipes"]},
              "fx": {f["id"]: f for f in timeline.faixa(tl, "destaques")["clipes"]}}
    el, dur = elementos(tl), tl["projeto"]["duracao"]

    def estados_ate_o_fim(eh_legenda):
        sts = estados([e for e in el if (e[3][0] == "leg") == eh_legenda], dur)
        while sts and not sts[-1][2]:                          # depois do último desenho a camada acaba
            sts.pop()
        return sts

    tela, legendas = estados_ate_o_fim(False), estados_ate_o_fim(True)
    total, camadas, n_png = len(tela) + len(legendas), [], 0
    if tela:
        prontos = {c: desenhar_estado(tl, c, indice) for c in {s[2] for s in tela}}
        caixas = [cx for cx in (img.getbbox() for img in prontos.values()) if cx]
        x0, y0 = (min(c[k] for c in caixas) // 2 * 2 for k in (0, 1))
        x1, y1 = (min(lim, (max(c[k] for c in caixas) + 1) // 2 * 2) for k, lim in ((2, W), (3, H)))
        lista, n = _gravar_camada(ctx, pasta, "tela", tela, lambda c: prontos[c].crop((x0, y0, x1, y1)), 0, total)
        camadas.append((lista, x0, y0))
        n_png += n
    if legendas:
        faixa = graficos.faixa_da_legenda()
        lista, n = _gravar_camada(ctx, pasta, "legenda", legendas, lambda c: desenhar_estado(tl, c, indice, faixa),
                                  len(tela), total)
        camadas.append((lista, 0, faixa[0]))
        n_png += n
    return camadas, n_png


# --------------------------------------------------------------------------- #
# Som e imagem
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
        ffmpeg.extrair_som(fonte["caminho"], temporarios[0], sonoplastia.SR, 2, fonte.get("inicio", 0.0) + ini, fim - ini + 0.1)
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


def _soma(janelas, var="t"):
    return "+".join(f"between({var},{a:.3f},{b:.3f})" for a, b in janelas) or "0"


def compor(ctx, tl, sobreposicoes, som, saida):
    """O vídeo vertical final numa passada: do arquivo original ao .mp4 pronto, com o som já mixado."""
    fonte = tl["fontes"]["principal"]
    dur = tl["projeto"]["duracao"]
    sw, sh = fonte["largura"], fonte["altura"]
    regioes = tl["cortes"]
    ini, fim = regioes[0][0], regioes[-1][1]
    # só os quadros das partes que ficam, um colado no outro, no mesmo relógio de 30 fps do som
    expr = "+".join(f"gte(t,{a - ini - 0.004:.4f})*lt(t,{b - ini - 0.004:.4f})" for a, b in regioes)
    entra = f"[0:v]fps={FPS}:start_time=0,select='{expr}',settb=1/{FPS},setpts=N,tpad=stop_mode=clone:stop_duration=0.5"
    rosto = tl["apresentador"].get("rosto") or [0.4, 0.18, 0.2, 0.36]
    cor = CORES.get(tl["estilo"].get("cor", "natural"), CORES["natural"])["ffmpeg"]
    grade = f",{cor}" if cor else ""
    cenas = timeline.faixa(tl, "cenas")["clipes"]
    fx = timeline.faixa(tl, "destaques")["clipes"]

    entradas = ["-ss", f"{fonte.get('inicio', 0.0) + ini:.4f}", "-t", f"{fim - ini + 0.2:.4f}", "-i", fonte["caminho"]]
    grafo = []
    n = 1
    live = tl["apresentador"].get("live") if tl["apresentador"].get("layout") == "live" else None
    zooms = [(f["inicio"], f["fim"]) for f in fx if f["tipo"] == "zoom"]
    escala = max([f.get("escala", 1.12) for f in fx if f["tipo"] == "zoom"] or [1.12])
    if live:
        # webcam em cima (só a webcam, recortada na borda dela) e a tela embaixo
        grafo.append(entra + ",split=" + ("3[vc][vt][vp]" if cenas else "2[vc][vt]"))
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
        if live.get("caminho"):                      # a fatia do jogo anda atrás da ação
            tx = f"'{acompanhar.expressao(live['caminho'], sw, tw)}'"
        grafo.append(f"[vt]crop={tw}:{th}:{tx}:{ty},scale={W}:{H - chp}:flags=lanczos,setsar=1{grade}[tela]")
        grafo.append(f"[{cam}][tela]vstack=inputs=2,drawbox=x=0:y={chp - 3}:w={W}:h=6:color=black@0.9:t=fill[b0]")
        atual = "b0"
    else:
        grafo.append(entra + (",split=2[vf][vp]" if cenas else "[vf]"))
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
    for j, (lista, x, y) in enumerate(sobreposicoes):
        entradas += ["-f", "concat", "-safe", "0", "-i", lista]
        grafo.append(f"[{n}:v]fps={FPS},format=rgba[ov{j}]")
        grafo.append(f"[{atual}][ov{j}]overlay={x}:{y}:eof_action=pass[co{j}]")
        atual = f"co{j}"
        n += 1
    if tl["estilo"].get("barra_progresso", True):
        bh = _par(LAYOUT["barra"]["h"] * H)
        grafo.append(f"color=c=0xffd23f@0.95:s={W}x{bh}:r={FPS}:d={dur + 0.5:.3f}[barra]")
        grafo.append(f"[{atual}][barra]overlay=x='-w+w*t/{dur:.3f}':y=H-h[cb]")
        atual = "cb"
    grafo.append(f"[{atual}]format=yuv420p[vout]")

    entradas += ["-i", som]

    qualidade = tl["render"].get("qualidade", "alta")
    roteiro, quadros = _script(ctx, "composicao.txt", ";\n".join(grafo)), int(round(dur * FPS))

    def codificar(placa):
        _rodar_grafo(ctx, entradas, roteiro,
                     ["-map", "[vout]", "-map", f"{n}:a", *codificador.opcoes(placa, qualidade), "-r", str(FPS),
                      *SOM_FINAL, "-ar", "48000", "-movflags", "+faststart", "-t", f"{dur:.3f}", saida],
                     quadros, "Renderizando")

    placa = codificador.escolher()
    if placa:
        try:
            codificar(placa)
            if abs(ffmpeg.info(saida)["duracao"] - dur) < 0.5:
                return codificador.PLACAS[placa]["nome"]
        except ffmpeg.FFmpegError:
            if ctx.cancelado():
                raise
        codificador.guardar(None)                             # a placa falhou num vídeo de verdade: não insiste nela
        ctx.log(f"A placa {codificador.PLACAS[placa]['nome']} falhou neste vídeo. Refazendo pelo processador.", "aviso", AGENTE)
    codificar(None)
    return None


def executar(ctx):
    tl = ctx.tl
    dur = tl["projeto"]["duracao"]
    if dur <= 0:
        raise ValueError("A linha do tempo está vazia.")
    fonte = tl["fontes"]["principal"]
    if not os.path.exists(fonte["caminho"]):
        raise FileNotFoundError(f"O vídeo original ({fonte['nome']}) não está mais na pasta. Coloque ele de volta para renderizar.")
    if fonte.get("assinatura") and fonte["assinatura"][0] != os.path.getsize(fonte["caminho"]):
        raise ValueError("O vídeo original foi trocado por outro depois desta edição. Edite o vídeo novo do começo.")
    t0 = time.time()
    (ctx.pasta / "render" / "bruto_cortado.mkv").unlink(missing_ok=True)      # cópia pesada das versões antigas
    ctx.cartao(AGENTE, "render", "Conferência e renderização")
    qualidade = (tl.get("render") or {}).get("qualidade") or ctx.projeto.get("render", {}).get("qualidade") or "alta"
    tl["render"] = {"estado": "renderizando", "saida": None, "qualidade": qualidade}
    ctx.tarefa(AGENTE, "Desenhando legendas, selos e título")
    sobre, n_png = gerar_sobreposicoes(ctx, tl, ctx.pasta / "render" / "sobreposicoes")
    ctx.log(f"{n_png} quadros de sobreposição desenhados.", "info", AGENTE)
    ctx.tarefa(AGENTE, "Mixando o som")
    som, medidas = mixar(ctx, tl)
    ctx.log(f"Som mixado: {medidas['efeitos']} efeitos no lugar, volume final em {tl['audio'].get('alvo_lufs', -14):.0f} LUFS.",
            "info", AGENTE)
    post = tl.get("postagem") or postagem.gerar(tl, ctx.projeto)
    # cada vídeo pronto ganha a sua pasta em output/: o vídeo e o .txt para postar, com o título no nome
    pasta, nome = entrega.preparar(ctx.projeto, post)
    saida = pasta / nome
    ctx.tarefa(AGENTE, "Renderizando o vídeo final")
    placa = compor(ctx, tl, sobre, som, saida)
    info = ffmpeg.info(saida)
    gosto.registrar(saida, ctx.projeto.get("motivos"))    # se o dono aprovar, o sistema sabe por que este corte foi escolhido
    postagem.salvar(post, saida, tl.get("creditos"))      # o .txt com o mesmo nome do vídeo
    tamanho = saida.stat().st_size / 1e6
    segundos = time.time() - t0
    rel = pasta.relative_to(config.OUTPUT).as_posix()
    tl["render"] = {"estado": "pronto", "saida": str(saida), "url": ctx.url(saida), "tamanho_mb": round(tamanho, 1),
                    "duracao": info["duracao"], "segundos": round(segundos, 1), "postagem": post,
                    "pasta": f"output/{rel}", "qualidade": qualidade}
    ctx.ev("render", AGENTE, fase="Pronto", quadro=int(round(dur * FPS)), quadros=int(round(dur * FPS)))
    ctx.ev("render_fim", AGENTE, **tl["render"], nome=nome)
    ctx.log(f"Vídeo pronto: output/{rel}/{nome} ({tamanho:.1f} MB, {info['largura']}x{info['altura']}, "
            f"{info['duracao']:.1f} s) em {segundos:.0f} s" + (f" com a placa {placa}." if placa else "."), "ok", AGENTE)
    ctx.log(f"Título para postar: “{post['titulo']}” (na pasta output/{rel}: o vídeo e o .txt com o mesmo nome).",
            "ok", AGENTE)
    nuvem.acordar()                                       # se o dono ligou, salva no GitHub em segundo plano
    ctx.cartao(AGENTE, "render", "Conferência e renderização", estado="fechar")
    ctx.cartao("vision", "conferencia", "Conferência", estado="fechar")
    return f"{nome} · {tamanho:.1f} MB"
