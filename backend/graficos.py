"""Tudo o que é desenhado por cima do vídeo, feito com o Pillow como PNGs
transparentes de 1080x1920: legendas (com a palavra falada acesa), selos,
carimbos, o título de abertura, a moldura do cartão do apresentador e as
cenas geradas quando não há cena de apoio para um assunto.
"""
import math
import random
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import config
from .estilos import LAYOUT, LEGENDAS

W, H = config.LARGURA, config.ALTURA


@lru_cache(maxsize=64)
def fonte(nome, tamanho):
    caminho = config.FONTES / nome
    try:
        return ImageFont.truetype(str(caminho), int(tamanho))
    except OSError:
        return ImageFont.load_default(size=int(tamanho))


def _rgb(hexa, alfa=255):
    h = hexa.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alfa)


def _largura(texto, f, contorno=0):
    x0, _, x1, _ = f.getbbox(texto, stroke_width=contorno)
    return x1 - x0


def _quebrar(palavras, f, max_w, contorno, espaco):
    """Quebra de linhas gulosa; devolve [[(idx, palavra), ...], ...]."""
    linhas, atual, w_atual = [], [], 0
    for i, p in enumerate(palavras):
        wp = _largura(p, f, contorno)
        novo = wp if not atual else w_atual + espaco + wp
        if atual and novo > max_w:
            linhas.append(atual)
            atual, w_atual = [(i, p)], wp
        else:
            atual.append((i, p))
            w_atual = novo
    if atual:
        linhas.append(atual)
    return linhas


def faixa_da_legenda():
    """(topo, altura) em pixels da faixa do rodapé onde toda legenda cabe, com contorno, brilho e o pulo de entrada."""
    meia = 230
    topo = int(H * LAYOUT["legenda_y"]) - meia
    return topo, min(H - topo, meia * 2)


def legenda(palavras, ativa, preset="bloco", maiusculas=True, escala=1.0, y_centro=None, recorte=None):
    """Quadro inteiro RGBA com a frase da legenda; a palavra ``ativa`` fica acesa.

    ``recorte`` = (topo, altura) desenha só essa faixa da tela (``faixa_da_legenda``): o mesmo desenho,
    várias vezes mais rápido, porque o resto do quadro seria vazio.
    """
    topo, alto = recorte or (0, H)
    st = LEGENDAS.get(preset, LEGENDAS["bloco"])
    palavras = [p.upper() if maiusculas else p for p in palavras]
    tamanho = st["tamanho"] * escala
    max_w = W * LAYOUT["legenda_largura"]
    contorno = st["contorno_px"]
    while True:
        f = fonte(st["fonte"], tamanho)
        espaco = int(tamanho * 0.28)
        linhas = _quebrar(palavras, f, max_w, contorno, espaco)
        if len(linhas) <= 2 or tamanho < 48:
            break
        tamanho *= 0.9
    asc, desc = f.getmetrics()
    altura_linha = int((asc + desc) * 1.08)
    img = Image.new("RGBA", (W, alto), (0, 0, 0, 0))
    camada_brilho = Image.new("RGBA", (W, alto), (0, 0, 0, 0)) if st["modo"] == "brilho" else None
    d = ImageDraw.Draw(img)
    db = ImageDraw.Draw(camada_brilho) if camada_brilho else None
    y_centro = H * LAYOUT["legenda_y"] if y_centro is None else y_centro
    y = int(y_centro - altura_linha * len(linhas) / 2) - topo
    for linha in linhas:
        larguras = [_largura(p, f, contorno) for _, p in linha]
        total = sum(larguras) + espaco * (len(linha) - 1)
        x = int((W - total) / 2)
        for (i, p), wp in zip(linha, larguras):
            ativa_aqui = i == ativa
            cor = st["cor"]
            if ativa_aqui and st["modo"] == "caixa":
                pad_x, pad_y = int(tamanho * 0.16), int(tamanho * 0.06)
                d.rounded_rectangle([x - pad_x, y - pad_y + int(tamanho * 0.08), x + wp + pad_x, y + asc + desc - pad_y],
                                    radius=int(tamanho * 0.22), fill=_rgb(st["destaque"]))
                cor = st["destaque_texto"]
            elif ativa_aqui:
                cor = st["destaque_texto"]
            if db is not None:
                db.text((x, y), p, font=f, fill=_rgb(st["brilho"] if not ativa_aqui else st["destaque"]),
                        stroke_width=contorno + 6, stroke_fill=_rgb(st["brilho"] if not ativa_aqui else st["destaque"]))
            if st.get("sombra"):
                d.text((x + 4, y + 6), p, font=f, fill=(0, 0, 0, 150))
            d.text((x, y), p, font=f, fill=_rgb(cor), stroke_width=contorno,
                   stroke_fill=_rgb(st["contorno"]) if contorno else None)
            if ativa_aqui and st["modo"] == "sublinhado":
                base = y + asc + int(tamanho * 0.06)
                d.rounded_rectangle([x, base, x + wp, base + int(tamanho * 0.12)], radius=6, fill=_rgb(st["destaque"]))
            x += wp + espaco
        y += altura_linha
    if camada_brilho is not None:
        brilho = camada_brilho.filter(ImageFilter.GaussianBlur(14))
        brilho.alpha_composite(img)
        return brilho
    return img


def _girar_colar(base, peca, cx, cy, graus):
    peca = peca.rotate(graus, resample=Image.BICUBIC, expand=True)
    base.alpha_composite(peca, (int(cx - peca.width / 2), int(cy - peca.height / 2)))


def selo(texto, cor="#ffd23f", texto_cor="#111111", escala=1.0, y=None, x=None, graus=-4):
    """Um selo tipo etiqueta de preço: texto forte num bloco colorido arredondado, inclinado."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    f = fonte("Montserrat-Black.ttf", 62 * escala)
    tw = _largura(texto, f)
    asc, desc = f.getmetrics()
    pw, ph = int(tw + 96 * escala), int(asc + desc + 44 * escala)
    peca = Image.new("RGBA", (pw + 40, ph + 40), (0, 0, 0, 0))
    dp = ImageDraw.Draw(peca)
    dp.rounded_rectangle([26, 30, pw + 26, ph + 30], radius=int(22 * escala), fill=(0, 0, 0, 120))
    dp.rounded_rectangle([20, 20, pw + 20, ph + 20], radius=int(22 * escala), fill=_rgb(cor))
    dp.ellipse([20 + 26 * escala, 20 + ph / 2 - 9 * escala, 20 + 44 * escala, 20 + ph / 2 + 9 * escala], fill=_rgb(texto_cor))
    dp.text((20 + 60 * escala, 20 + 20 * escala), texto, font=f, fill=_rgb(texto_cor))
    _girar_colar(img, peca, W / 2 if x is None else x, H * LAYOUT["selo_y"] if y is None else y, graus)
    return img


def carimbo(texto, cor="#ff3b3b", escala=1.0, graus=-11, seed=5):
    """Um carimbo atravessando o meio da tela (ex.: LIXO!)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    f = fonte("Anton-Regular.ttf", 190 * escala)
    tw = _largura(texto, f)
    asc, desc = f.getmetrics()
    pw, ph = int(tw + 90 * escala), int(asc + desc + 30 * escala)
    peca = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    dp = ImageDraw.Draw(peca)
    borda = int(14 * escala)
    dp.rounded_rectangle([borda // 2, borda // 2, pw - borda // 2, ph - borda // 2], radius=int(26 * escala),
                         outline=_rgb(cor), width=borda)
    dp.text(((pw - tw) / 2, 8 * escala), texto, font=f, fill=_rgb(cor))
    # tinta gasta: fura a transparência em pontos aleatórios para parecer carimbo
    rng = random.Random(seed)
    alfa = peca.getchannel("A")
    da = ImageDraw.Draw(alfa)
    for _ in range(int(pw * ph / 900)):
        rx, ry = rng.uniform(0, pw), rng.uniform(0, ph)
        r = rng.uniform(1, 4.5) * escala
        da.ellipse([rx - r, ry - r, rx + r, ry + r], fill=0)
    peca.putalpha(alfa)
    _girar_colar(img, peca, W / 2, H * 0.47, graus)
    return img


def escala_do_titulo(linhas, escala=1.0):
    """A maior escala, até ``escala``, em que a linha mais comprida ainda cabe na largura da tela."""
    f = fonte("Montserrat-Black.ttf", 58)
    maior = max((sum(_largura(p, f) for p in linha.split()) + 16 * linha.count(" ") for linha in linhas), default=1)
    return round(min(escala, (W * 0.90) / (maior + 48)), 3)


def titulo(linhas, destaque=None, cor_destaque="#ff3d8b", escala=1.0, y=None):
    """Título de abertura: cada linha no seu próprio bloco branco, como nos shorts de referência.

    ``y`` (fração da altura) põe o primeiro bloco em outro lugar: é assim que o gancho dos cortes de
    live fica abaixo da webcam. Linha comprida diminui até caber na largura.
    """
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    escala = escala_do_titulo(linhas, escala)
    f = fonte("Montserrat-Black.ttf", 58 * escala)
    asc, desc = f.getmetrics()
    y = H * (LAYOUT["titulo_y"] if y is None else y) + 10 * escala
    destaque = (destaque or "").upper()
    for linha in linhas:
        palavras = linha.split()
        esp = int(16 * escala)
        larg = [_largura(p, f) for p in palavras]
        total = sum(larg) + esp * (len(palavras) - 1)
        pad = int(24 * escala)
        x0 = (W - total) / 2
        d.rounded_rectangle([x0 - pad, y - 10 * escala, x0 + total + pad, y + asc + desc + 10 * escala],
                            radius=int(16 * escala), fill=(255, 255, 255, 245))
        x = x0
        for p, wp in zip(palavras, larg):
            limpo = p.strip(",.!?:;").upper()
            cor = cor_destaque if destaque and limpo and limpo in destaque.split() else "#101014"
            d.text((x, y), p, font=f, fill=_rgb(cor))
            x += wp + esp
        y += (asc + desc) + 34 * escala
    return img


def moldura_pip(cor="#9b7bff"):
    """A borda e o brilho do cartão do apresentador (o vídeo entra dentro dele)."""
    p = LAYOUT["pip"]
    x, y, w, h, r = p["x"] * W, p["y"] * H, p["w"] * W, p["h"] * H, p["raio"]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    brilho = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(brilho).rounded_rectangle([x - 6, y - 6, x + w + 6, y + h + 6], radius=r + 6,
                                             outline=_rgb(cor, 200), width=16)
    img.alpha_composite(brilho.filter(ImageFilter.GaussianBlur(12)))
    ImageDraw.Draw(img).rounded_rectangle([x - 3, y - 3, x + w + 3, y + h + 3], radius=r + 3,
                                          outline=(255, 255, 255, 235), width=6)
    return img


def mascara_pip():
    """Máscara em tons de cinza (branco = visível) com os cantos arredondados do cartão."""
    p = LAYOUT["pip"]
    w, h, r = int(p["w"] * W), int(p["h"] * H), p["raio"]
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=255)
    return m


def flash(alfa):
    return Image.new("RGBA", (W, H), (255, 255, 255, int(255 * alfa)))


PALETA_CENAS = [("#3b0764", "#ff3d8b"), ("#0c4a6e", "#22d3ee"), ("#064e3b", "#3ddc97"),
                ("#7c2d12", "#ff9f43"), ("#1e1b4b", "#9b7bff"), ("#422006", "#ffd23f")]


def cena(titulo_txt, palavra, indice=0, largura=W, altura=H):
    """Uma cena gerada para um assunto sem cena de apoio: degradê, formas e o assunto em letras grandes."""
    import numpy as np
    c1, c2 = PALETA_CENAS[indice % len(PALETA_CENAS)]
    a, b = np.array(_rgb(c1)[:3], dtype=np.float32), np.array(_rgb(c2)[:3], dtype=np.float32)
    xs = np.linspace(0, 1, largura, dtype=np.float32)[None, :]
    ys = np.linspace(0, 1, altura, dtype=np.float32)[:, None]
    k = np.clip(xs * 0.45 + ys * 0.75 - 0.1, 0, 1)[..., None]
    img = Image.fromarray((a + (b - a) * k).astype(np.uint8), "RGB").convert("RGBA")
    deco = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    dd = ImageDraw.Draw(deco)
    rng = random.Random(indice * 17 + 3)
    for _ in range(9):
        r = rng.uniform(60, 260)
        cx, cy = rng.uniform(0, largura), rng.uniform(0, altura)
        dd.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 255, 255, rng.randint(25, 60)), width=rng.randint(3, 9))
    for i in range(14):
        y0 = altura * (0.12 + i * 0.06)
        dd.line([(0, y0), (largura, y0 - largura * 0.35)], fill=(255, 255, 255, 14), width=2)
    img.alpha_composite(deco.filter(ImageFilter.GaussianBlur(1.2)))
    d = ImageDraw.Draw(img)
    grande = (palavra or titulo_txt or "").upper()[:14]
    tam = 210
    while tam > 90 and _largura(grande, fonte("Anton-Regular.ttf", tam)) > largura * 0.86:
        tam -= 10
    f = fonte("Anton-Regular.ttf", tam)
    tw = _largura(grande, f)
    y = altura * 0.40
    d.text(((largura - tw) / 2 + 8, y + 10), grande, font=f, fill=(0, 0, 0, 110))
    d.text(((largura - tw) / 2, y), grande, font=f, fill=(255, 255, 255, 255))
    if titulo_txt and titulo_txt.upper() != grande:
        fs = fonte("Inter-Bold.otf", 46)
        sub = titulo_txt[:34]
        sw = _largura(sub, fs)
        d.rounded_rectangle([(largura - sw) / 2 - 26, y + tam * 1.2, (largura + sw) / 2 + 26, y + tam * 1.2 + 76],
                            radius=38, fill=(255, 255, 255, 230))
        d.text(((largura - sw) / 2, y + tam * 1.2 + 12), sub, font=fs, fill=_rgb(c1))
    return img.convert("RGB")


def miniatura(img, largura=240):
    w, h = img.size
    return img.resize((largura, int(h * largura / w)), Image.LANCZOS)


def curva_ease(x):
    """Curva tipo easeOutBack de 0 a 1, usada na escala dos elementos que surgem."""
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * math.pow(x - 1, 3) + c1 * math.pow(x - 1, 2)
