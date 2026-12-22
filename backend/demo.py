"""Modo demonstração: mídia de verdade feita na hora, para o sistema editar algo
na primeira vez que abre, sem câmera, sem chave de API e sem download.

* input/demo/apresentador.mp4  um "apresentador" 1280x720 falando (deitado de
  propósito: a edição precisa reenquadrar para 9:16), com uma voz parecida com fala
* input/demo/broll/*.mp4       cenas de apoio animadas, com etiquetas no nome do arquivo
* input/demo/music/trilha.wav  uma base de 90 BPM feita com numpy
* input/demo/transcricao.json  o tempo exato de cada palavra falada
"""
import json
import math
import random
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import config, ffmpeg, sintese

PASTA = config.INPUT / "demo"
ROTEIRO = [
    ("Meses atrás, editar um vídeo desses levava horas.", 0.5),
    ("Você tinha que pensar no roteiro, separar o material, cortar os silêncios e ainda procurar uma trilha.", 0.5),
    ("Eram horas de trabalho jogadas no lixo.", 1.4),
    ("Hoje a inteligência artificial faz tudo isso em poucos minutos.", 0.55),
    ("Primeiro ela ouve o áudio e transcreve cada palavra.", 0.5),
    ("Depois divide o roteiro por assunto e escolhe as cenas certas.", 1.25),
    ("As legendas entram sincronizadas, palavra por palavra.", 0.5),
    ("A trilha abaixa sozinha quando você fala.", 0.5),
    ("E no final o vídeo sai pronto, em mil e oitenta por mil novecentos e vinte.", 1.3),
    ("Se você ainda não usa IA no seu conteúdo, está deixando dinheiro na mesa.", 0.55),
    ("Comenta EU QUERO que eu te mostro como.", 0.0),
]
ROSTO = [0.348, 0.222, 0.144, 0.29]   # o rosto do apresentador no quadro (x, y, largura, altura, normalizados)
PROJETO = {
    "nome": "Demonstração: a IA edita em minutos",
    "demo": True,
    "entrada": "input/demo/apresentador.mp4",
    "transcricao": "input/demo/transcricao.json",
    "pasta_broll": "input/demo/broll",
    "pasta_musica": "input/demo/music",
    "apresentador": {"rosto": ROSTO, "layout": "cheio"},      # uma pessoa falando de perto, não uma live
}


def _ffmpeg_pipe(destino, largura, altura, fps, audio=None, extra=()):
    cmd = [ffmpeg.binario(), "-hide_banner", "-loglevel", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{largura}x{altura}", "-r", str(fps), "-i", "-"]
    if audio:
        cmd += ["-i", str(audio), "-c:a", "aac", "-b:a", "160k", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", *extra, str(destino)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, **ffmpeg._sem_janela())


def _fechar(p):
    p.stdin.close()
    err = p.stderr.read().decode("utf-8", "replace")
    p.wait()
    if p.returncode != 0:
        raise ffmpeg.FFmpegError("Falha ao gerar a mídia da demonstração:\n" + err[-800:])


# --------------------------------------------------------------------------- #
# Apresentador
# --------------------------------------------------------------------------- #
def _fundo(w, h):
    xs = np.linspace(0, 1, w, dtype=np.float32)[None, :, None]
    ys = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    a = np.array([18, 22, 48], dtype=np.float32)
    b = np.array([70, 28, 92], dtype=np.float32)
    img = Image.fromarray(np.clip(a + (b - a) * (xs * 0.7 + ys * 0.3), 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    luzes = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(luzes)
    rng = random.Random(4)
    for _ in range(18):
        r = rng.uniform(18, 60)
        x, y = rng.uniform(0, w), rng.uniform(0, h * 0.7)
        cor = rng.choice([(255, 95, 162), (34, 211, 238), (255, 210, 63), (155, 123, 255)])
        d.ellipse([x - r, y - r, x + r, y + r], fill=(*cor, rng.randint(40, 90)))
    # ring light atrás do apresentador e uma mesa
    d.ellipse([w * 0.31, h * 0.06, w * 0.53, h * 0.06 + w * 0.22], outline=(255, 255, 255, 70), width=10)
    luzes = luzes.filter(ImageFilter.GaussianBlur(10))
    img.alpha_composite(luzes)
    d2 = ImageDraw.Draw(img)
    d2.rectangle([0, h * 0.86, w, h], fill=(20, 16, 34, 255))
    d2.line([(0, h * 0.86), (w, h * 0.86)], fill=(255, 95, 162, 255), width=3)
    # um letreiro neon "ON AIR" à direita
    d2.rounded_rectangle([w * 0.74, h * 0.16, w * 0.92, h * 0.27], radius=14, outline=(255, 61, 139, 255), width=5)
    for i, x in enumerate(np.linspace(w * 0.765, w * 0.895, 5)):
        d2.rounded_rectangle([x - 9, h * 0.19, x + 9, h * 0.24], radius=4, fill=(255, 61, 139, 220 if i % 2 else 160))
    return img


def _sprite_corpo(esc=4):
    """Cabeça, cabelo e camisa do apresentador, desenhados grandes e reduzidos (bordas suaves)."""
    w, h = 420 * esc, 470 * esc
    s = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(s)
    cx = w / 2
    d.polygon([(cx - 190 * esc, h), (cx - 165 * esc, 300 * esc), (cx - 60 * esc, 262 * esc), (cx + 60 * esc, 262 * esc),
               (cx + 165 * esc, 300 * esc), (cx + 190 * esc, h)], fill=(255, 95, 162, 255))
    d.polygon([(cx - 60 * esc, 262 * esc), (cx, 330 * esc), (cx + 60 * esc, 262 * esc)], fill=(245, 245, 250, 255))
    d.rectangle([cx - 30 * esc, 210 * esc, cx + 30 * esc, 275 * esc], fill=(214, 160, 128, 255))
    d.ellipse([cx - 110 * esc, 10 * esc, cx + 110 * esc, 200 * esc], fill=(40, 26, 30, 255))        # cabelo de trás
    d.ellipse([cx - 92 * esc, 40 * esc, cx + 92 * esc, 250 * esc], fill=(226, 172, 140, 255))      # rosto
    d.ellipse([cx - 104 * esc, 120 * esc, cx - 80 * esc, 165 * esc], fill=(214, 160, 128, 255))   # orelhas
    d.ellipse([cx + 80 * esc, 120 * esc, cx + 104 * esc, 165 * esc], fill=(214, 160, 128, 255))
    d.pieslice([cx - 100 * esc, 18 * esc, cx + 100 * esc, 170 * esc], 180, 360, fill=(40, 26, 30, 255))  # franja
    d.line([(cx - 52 * esc, 106 * esc), (cx - 18 * esc, 100 * esc)], fill=(40, 26, 30, 255), width=7 * esc)
    d.line([(cx + 18 * esc, 100 * esc), (cx + 52 * esc, 106 * esc)], fill=(40, 26, 30, 255), width=7 * esc)
    d.line([(cx, 140 * esc), (cx - 8 * esc, 172 * esc), (cx + 4 * esc, 176 * esc)], fill=(190, 130, 104, 255), width=4 * esc)
    return s.resize((420, 470), Image.LANCZOS)


def _sprite_olhos(fechado, esc=4):
    w, h = 140 * esc, 40 * esc
    s = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(s)
    for cx in (35 * esc, 105 * esc):
        if fechado:
            d.line([(cx - 16 * esc, h / 2), (cx + 16 * esc, h / 2)], fill=(40, 26, 30, 255), width=5 * esc)
        else:
            d.ellipse([cx - 17 * esc, h / 2 - 11 * esc, cx + 17 * esc, h / 2 + 11 * esc], fill=(255, 255, 255, 255))
            d.ellipse([cx - 8 * esc, h / 2 - 8 * esc, cx + 8 * esc, h / 2 + 8 * esc], fill=(45, 30, 24, 255))
            d.ellipse([cx - 2 * esc, h / 2 - 6 * esc, cx + 3 * esc, h / 2 - 1 * esc], fill=(255, 255, 255, 255))
    return s.resize((140, 40), Image.LANCZOS)


def _sprite_boca(abertura, esc=4):
    w, h = 90 * esc, 60 * esc
    s = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(s)
    ab = (4 + abertura * 30) * esc
    largura = (46 - abertura * 8) * esc
    d.ellipse([w / 2 - largura / 2, 14 * esc, w / 2 + largura / 2, 14 * esc + ab], fill=(120, 30, 46, 255))
    if abertura > 0.25:
        d.rectangle([w / 2 - largura / 2 + 6 * esc, 14 * esc + 2 * esc, w / 2 + largura / 2 - 6 * esc, 14 * esc + 7 * esc],
                    fill=(250, 250, 250, 255))
        d.ellipse([w / 2 - largura / 4, 14 * esc + ab * 0.55, w / 2 + largura / 4, 14 * esc + ab], fill=(214, 92, 110, 255))
    return s.resize((90, 60), Image.LANCZOS)


def _apresentador(destino, voz_wav, voz, duracao):
    w, h, fps = 1280, 720, config.FPS
    fundo = _fundo(w, h)
    corpo = _sprite_corpo()
    olhos = [_sprite_olhos(False), _sprite_olhos(True)]
    bocas = [_sprite_boca(i / 11) for i in range(12)]
    # a boca abre conforme o volume da voz, quadro a quadro
    por_quadro = sintese.SR // fps
    n_quadros = int(duracao * fps)
    env = np.array([np.sqrt(np.mean(voz[i * por_quadro:(i + 1) * por_quadro] ** 2) + 1e-12) for i in range(n_quadros)])
    env = np.clip(env / (np.percentile(env, 97) or 1), 0, 1)
    env = np.convolve(env, np.ones(2) / 2, mode="same")
    p = _ffmpeg_pipe(destino, w, h, fps, audio=voz_wav)
    cx0, cy0 = int(w * 0.42), 120
    for i in range(n_quadros):
        t = i / fps
        quadro = fundo.copy()
        dx = int(3 * math.sin(t * 1.3))
        dy = int(2 * math.sin(t * 2.1) + env[i] * 2)
        x, y = cx0 - corpo.width // 2 + dx, cy0 + dy
        quadro.alpha_composite(corpo, (x, y))
        piscando = (t % 3.4) < 0.12
        quadro.alpha_composite(olhos[1 if piscando else 0], (x + corpo.width // 2 - 70, y + 113))
        quadro.alpha_composite(bocas[int(round(env[i] * 11))], (x + corpo.width // 2 - 45, y + 186))
        p.stdin.write(quadro.convert("RGB").tobytes())
    _fechar(p)


# --------------------------------------------------------------------------- #
# Cenas de B-roll (animadas, 540x960)
# --------------------------------------------------------------------------- #
def _grad(w, h, c1, c2):
    xs = np.linspace(0, 1, w, dtype=np.float32)[None, :, None]
    ys = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    a, b = np.array(c1, dtype=np.float32), np.array(c2, dtype=np.float32)
    return Image.fromarray(np.clip(a + (b - a) * (ys * 0.8 + xs * 0.2), 0, 255).astype(np.uint8), "RGB")


def _cena_relogio(d, w, h, t):
    cx, cy, r = w / 2, h * 0.45, w * 0.34
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 247, 237), outline=(124, 45, 18), width=12)
    for k in range(12):
        a = k / 12 * 2 * math.pi
        d.line([(cx + math.sin(a) * r * 0.8, cy - math.cos(a) * r * 0.8), (cx + math.sin(a) * r * 0.92, cy - math.cos(a) * r * 0.92)],
               fill=(124, 45, 18), width=8)
    am = t * 4 * math.pi
    ah = t * math.pi / 2 + 1.2
    d.line([(cx, cy), (cx + math.sin(am) * r * 0.78, cy - math.cos(am) * r * 0.78)], fill=(17, 17, 17), width=10)
    d.line([(cx, cy), (cx + math.sin(ah) * r * 0.5, cy - math.cos(ah) * r * 0.5)], fill=(255, 61, 61), width=14)
    d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], fill=(17, 17, 17))


def _cena_roteiro(d, w, h, t):
    d.rounded_rectangle([w * 0.12, h * 0.16, w * 0.88, h * 0.84], radius=26, fill=(250, 250, 255))
    linhas = int(1 + t * 12)
    for k in range(linhas):
        y = h * 0.24 + k * 46
        frac = 1.0 if k < linhas - 1 else (t * 12) % 1
        comp = (w * 0.6) * (0.55 + 0.45 * ((k * 37) % 10) / 10) * frac
        d.rounded_rectangle([w * 0.2, y, w * 0.2 + comp, y + 16], radius=8, fill=(155, 123, 255) if k % 3 == 0 else (60, 60, 80))
    y = h * 0.24 + (linhas - 1) * 46
    d.ellipse([w * 0.2 + (w * 0.6) * ((t * 12) % 1) - 10, y - 6, w * 0.2 + (w * 0.6) * ((t * 12) % 1) + 18, y + 22], fill=(255, 61, 139))


def _cena_onda(d, w, h, t):
    n = 34
    for k in range(n):
        x = w * 0.08 + k * (w * 0.84 / n)
        amp = (0.25 + 0.75 * abs(math.sin(k * 0.55 + t * 9))) * (0.6 + 0.4 * math.sin(k * 0.21 + t * 3))
        alt = h * 0.32 * amp
        d.rounded_rectangle([x, h * 0.5 - alt / 2, x + w * 0.84 / n * 0.62, h * 0.5 + alt / 2], radius=6, fill=(255, 255, 255))
    d.ellipse([w / 2 - 60, h * 0.78 - 60, w / 2 + 60, h * 0.78 + 60], fill=(255, 95, 162))
    d.rounded_rectangle([w / 2 - 18, h * 0.78 - 36, w / 2 + 18, h * 0.78 + 14], radius=18, fill=(255, 255, 255))


def _cena_legenda(d, w, h, t):
    blocos = [("AS LEGENDAS", 0.3), ("ENTRAM", 0.45), ("NO RITMO", 0.6)]
    for k, (_, y) in enumerate(blocos):
        ini = k * 0.22
        if t < ini:
            continue
        s = min(1.0, (t - ini) / 0.12)
        larg = w * (0.62 - 0.08 * k) * (0.6 + 0.4 * s)
        x0 = (w - larg) / 2
        d.rounded_rectangle([x0, h * y, x0 + larg, h * y + 92], radius=22, fill=(255, 61, 139) if k == 1 else (255, 255, 255))
        for j in range(3):
            d.rounded_rectangle([x0 + 26 + j * (larg - 52) / 3, h * y + 34, x0 + 26 + (j + 0.8) * (larg - 52) / 3, h * y + 58],
                                radius=10, fill=(20, 20, 30))


def _cena_trilha(d, w, h, t):
    for k in range(5):
        x = w * (0.18 + k * 0.16)
        y = h * (0.42 + 0.08 * math.sin(t * 8 + k))
        d.ellipse([x - 26, y - 18, x + 26, y + 18], fill=(255, 255, 255))
        d.rectangle([x + 20, y - 120, x + 28, y], fill=(255, 255, 255))
        d.polygon([(x + 28, y - 120), (x + 70, y - 96), (x + 28, y - 84)], fill=(255, 255, 255))
    for k in range(20):
        alt = h * 0.12 * (0.3 + 0.7 * abs(math.sin(k * 0.8 + t * 10)))
        x = w * 0.1 + k * w * 0.04
        d.rectangle([x, h * 0.82 - alt, x + w * 0.028, h * 0.82], fill=(255, 210, 63))


def _cena_pronto(d, w, h, t):
    d.rounded_rectangle([w * 0.24, h * 0.14, w * 0.76, h * 0.86], radius=48, fill=(15, 18, 30), outline=(255, 255, 255), width=10)
    d.polygon([(w * 0.44, h * 0.42), (w * 0.44, h * 0.56), (w * 0.58, h * 0.49)], fill=(255, 255, 255))
    d.rounded_rectangle([w * 0.3, h * 0.74, w * 0.7, h * 0.755], radius=6, fill=(60, 60, 80))
    d.rounded_rectangle([w * 0.3, h * 0.74, w * 0.3 + w * 0.4 * min(1, t * 1.25), h * 0.755], radius=6, fill=(61, 220, 151))
    if t > 0.8:
        d.ellipse([w * 0.6, h * 0.12, w * 0.84, h * 0.12 + w * 0.24], fill=(61, 220, 151))
        d.line([(w * 0.66, h * 0.19), (w * 0.71, h * 0.215), (w * 0.79, h * 0.16)], fill=(255, 255, 255), width=14)


def _cena_dinheiro(d, w, h, t):
    rng = random.Random(2)
    for k in range(16):
        x = rng.uniform(w * 0.1, w * 0.9)
        atraso = rng.uniform(0, 0.6)
        y = min(h * 0.8 - (k % 5) * 18, -80 + (t - atraso) * h * 2.2) if t > atraso else -100
        d.ellipse([x - 40, y - 40, x + 40, y + 40], fill=(255, 210, 63), outline=(180, 130, 10), width=6)
        d.ellipse([x - 22, y - 22, x + 22, y + 22], outline=(180, 130, 10), width=5)
    d.rectangle([0, h * 0.84, w, h], fill=(20, 60, 40))


def _cena_ia(d, w, h, t):
    rng = random.Random(9)
    nos = [(rng.uniform(w * 0.1, w * 0.9), rng.uniform(h * 0.15, h * 0.85)) for _ in range(16)]
    for i, (x1, y1) in enumerate(nos):
        for j in range(i + 1, len(nos)):
            x2, y2 = nos[j]
            if math.hypot(x2 - x1, y2 - y1) < w * 0.38:
                d.line([(x1, y1), (x2, y2)], fill=(34, 211, 238), width=3)
                f = (t * 2 + i * 0.13) % 1
                d.ellipse([x1 + (x2 - x1) * f - 6, y1 + (y2 - y1) * f - 6, x1 + (x2 - x1) * f + 6, y1 + (y2 - y1) * f + 6],
                          fill=(255, 255, 255))
    for i, (x, y) in enumerate(nos):
        r = 14 + 6 * math.sin(t * 6 + i)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(155, 123, 255))


def _cena_corte(d, w, h, t):
    n = 30
    for k in range(n):
        x = w * 0.06 + k * (w * 0.88 / n)
        corte = 10 <= k <= 14 or 21 <= k <= 23
        if corte and t > 0.35:
            continue
        alt = h * 0.25 * (0.3 + 0.7 * abs(math.sin(k * 0.7)))
        cor = (255, 93, 93) if corte else (255, 255, 255)
        d.rounded_rectangle([x, h * 0.45 - alt / 2, x + w * 0.88 / n * 0.6, h * 0.45 + alt / 2], radius=5, fill=cor)
    sx = w * (0.1 + 0.8 * t)
    d.ellipse([sx - 34, h * 0.7 - 34, sx + 34, h * 0.7 + 34], outline=(255, 255, 255), width=8)
    d.ellipse([sx - 34, h * 0.7 + 26, sx + 34, h * 0.7 + 94], outline=(255, 255, 255), width=8)
    d.line([(sx + 20, h * 0.7 + 10), (sx + 90, h * 0.7 + 50)], fill=(255, 255, 255), width=8)
    d.line([(sx + 20, h * 0.7 + 50), (sx + 90, h * 0.7 + 10)], fill=(255, 255, 255), width=8)


CENAS = [
    ("relogio-tempo-horas-demora", ((124, 45, 18), (255, 159, 67)), _cena_relogio),
    ("roteiro-ideias-escrever-pensar-assunto", ((46, 16, 101), (155, 123, 255)), _cena_roteiro),
    ("silencios-corte-tesoura-material-separar", ((60, 10, 20), (255, 93, 93)), _cena_corte),
    ("audio-onda-ouvir-transcricao-voz-palavra", ((80, 7, 50), (255, 95, 162)), _cena_onda),
    ("legendas-texto-palavras-sincronizadas", ((66, 32, 6), (255, 210, 63)), _cena_legenda),
    ("trilha-musica-som-fala", ((4, 47, 46), (20, 184, 166)), _cena_trilha),
    ("video-pronto-celular-final-cenas", ((12, 30, 80), (78, 168, 255)), _cena_pronto),
    ("dinheiro-moedas-mesa-lucro-conteudo", ((5, 46, 22), (61, 220, 151)), _cena_dinheiro),
    ("inteligencia-artificial-ia-cerebro-minutos", ((8, 20, 40), (34, 211, 238)), _cena_ia),
]


def _broll(destino, cores, desenho, segundos=4.0):
    w, h, fps = 540, 960, config.FPS
    fundo = _grad(w, h, *cores)
    p = _ffmpeg_pipe(destino, w, h, fps)
    n = int(segundos * fps)
    for i in range(n):
        img = fundo.copy()
        desenho(ImageDraw.Draw(img), w, h, i / max(1, n - 1))
        p.stdin.write(img.tobytes())
    _fechar(p)


# --------------------------------------------------------------------------- #
def preparar(forcar=False, avisar=None):
    """Faz (ou reaproveita) a mídia da demonstração; devolve o dict do project.json da demonstração."""
    avisar = avisar or (lambda *_: None)
    PASTA.mkdir(parents=True, exist_ok=True)
    (PASTA / "broll").mkdir(exist_ok=True)
    (PASTA / "music").mkdir(exist_ok=True)
    video = PASTA / "apresentador.mp4"
    transcricao = PASTA / "transcricao.json"
    if forcar or not video.exists() or not transcricao.exists():
        avisar("Gravando a voz da demonstração…")
        voz, palavras = sintese.voz_demo(ROTEIRO)
        voz_wav = PASTA / "voz.wav"
        sintese.salvar_wav(voz_wav, voz)
        duracao = voz.size / sintese.SR
        avisar("Filmando o apresentador da demonstração…")
        _apresentador(video, voz_wav, voz, duracao)
        transcricao.write_text(json.dumps({"idioma": "pt", "palavras": palavras}, ensure_ascii=False, indent=1),
                               encoding="utf-8")
    for nome, cores, desenho in CENAS:
        destino = PASTA / "broll" / f"{nome}.mp4"
        if forcar or not destino.exists():
            avisar(f"Gerando a cena {nome.split('-')[0]}…")
            _broll(destino, cores, desenho)
    musica = PASTA / "music" / "trilha-demo.wav"
    if forcar or not musica.exists():
        avisar("Compondo a trilha da demonstração…")
        sintese.salvar_wav(musica, sintese.trilha(75.0))
    return dict(PROJETO)
