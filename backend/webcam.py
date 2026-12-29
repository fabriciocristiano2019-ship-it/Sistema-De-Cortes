"""Acha o rosto e, em vídeo de live, o quadro exato da webcam.

Vídeo de live (deitado, com a webcam num canto por cima do jogo ou da tela) vira o
formato "live": a webcam em cima, recortada exatamente na borda dela (sem pegar o fundo
em volta), e a tela embaixo. Vídeo de uma pessoa falando continua no formato "cheio":
o quadro 9:16 segue o rosto.

Como acha a borda da webcam: em vários quadros do vídeo, procura em volta do rosto as
linhas retas que aparecem em quase todos eles (a moldura da webcam fica parada, o jogo
muda). Em cada lado, a borda é a linha em que, de um lado, a imagem fica parada (webcam)
e, do outro, mexe (jogo). Sem movimento para decidir, vale a linha mais contínua ou a
borda do quadro. Na dúvida, corta um pouco da webcam, mas nunca mostra o fundo.
"""
from pathlib import Path

import numpy as np

AMOSTRAS = 12
LARGURA_ANALISE = 960          # os quadros são reduzidos para a análise ficar rápida
LIMIAR_BORDA = 16              # diferença de brilho entre dois pixels vizinhos que conta como borda
CONTINUIDADE = 0.6             # parte da linha que precisa ser borda para valer como moldura
ROSTO_LIVE = 0.30              # rosto menor que isto (fração da altura) num vídeo deitado = webcam de live


def _quadros(entrada, dur, n=AMOSTRAS, ini=0.0, largura=1920):
    """``n`` quadros espalhados pelo trecho [ini, ini + dur].

    Primeiro tenta os quadros inteiros do vídeo (os que abrem sem depender dos vizinhos), vários ao mesmo
    tempo: numa live em 2K leva 1 segundo, e não 6. Vídeo com poucos quadros inteiros vai pelo jeito lento.
    """
    from concurrent.futures import ThreadPoolExecutor

    import cv2

    from . import ffmpeg

    def um(k):
        try:
            r = ffmpeg.rodar(["-threads", "1", "-noaccurate_seek", "-ss", f"{ini + dur * (k + 0.5) / n:.3f}", "-i", entrada, "-frames:v", "1",
                              "-an", "-vf", f"setpts=0,scale='min({largura},iw)':-2", "-c:v", "bmp", "-f", "image2pipe", "-"], timeout=60)
            return cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_COLOR)
        except Exception:  # noqa: BLE001 - um quadro a menos não atrapalha; faltando muitos, vale o jeito lento
            return None

    with ThreadPoolExecutor(4) as ex:
        rapidos = [q for q in ex.map(um, range(n)) if q is not None]
    diferentes = [q for k, q in enumerate(rapidos) if not any(np.array_equal(q, r) for r in rapidos[:k])]
    if len(diferentes) >= min(n, 6):
        return diferentes
    cap = cv2.VideoCapture(str(entrada))
    if not cap.isOpened():
        return []
    out = []
    for k in range(n):
        cap.set(cv2.CAP_PROP_POS_MSEC, (ini + dur * (k + 0.5) / n) * 1000)
        ok, q = cap.read()
        if ok:
            out.append(q)
    cap.release()
    return out


def _detector():
    """O detector de rosto do OpenCV, ou None. O arquivo é lido pelo Python e entregue pronto: no Windows, o OpenCV
    não abre arquivo em pasta com acento ("Usuários\\Fabrício", "Edição"), e todo corte dava erro."""
    import cv2
    if not hasattr(cv2, "CascadeClassifier") or not hasattr(cv2, "data"):
        return None                     # o OpenCV 5 tirou o detector de rosto clássico
    try:
        texto = (Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml").read_text(encoding="utf-8")
        dados = cv2.FileStorage(texto, cv2.FILE_STORAGE_READ | cv2.FILE_STORAGE_MEMORY)
        cascata = cv2.CascadeClassifier()
        return cascata if cascata.read(dados.getFirstTopLevelNode()) and not cascata.empty() else None
    except (OSError, cv2.error):
        return None


def _rosto(quadros):
    """Caixa do rosto (normalizada) que mais se repete entre os quadros."""
    import cv2
    cascata = _detector()
    if cascata is None:
        return None
    achados = []                        # (quadro, x, y, l, a) normalizados
    for k, q in enumerate(quadros):
        h, w = q.shape[:2]
        cinza = cv2.cvtColor(q, cv2.COLOR_BGR2GRAY)
        m = max(36, min(w, h) // 22)
        for x, y, fw, fh in cascata.detectMultiScale(cinza, 1.1, 6, minSize=(m, m)):
            achados.append((k, x / w, y / h, fw / w, fh / h))
    if not achados:
        return None

    def perto(a, b):
        return abs((a[1] + a[3] / 2) - (b[1] + b[3] / 2)) < 0.06 and abs((a[2] + a[4] / 2) - (b[2] + b[4] / 2)) < 0.08

    # o rosto de verdade aparece no mesmo lugar em vários quadros (o do jogo muda)
    melhor = max(achados, key=lambda a: (len({b[0] for b in achados if perto(a, b)}), a[3] * a[4]))
    grupo = [b for b in achados if perto(melhor, b)]
    return [round(float(np.median([g[i] for g in grupo])), 4) for i in range(1, 5)]


def formato(largura, altura, rosto):
    """'live' para vídeo deitado com rosto pequeno (webcam por cima da tela); senão 'cheio'."""
    return "live" if rosto and largura / altura >= 1.2 and rosto[3] < ROSTO_LIVE else "cheio"


def _escolher(cand, perfil, mexe_fora, mexe_dentro, limite, borda_no_alcance, base=0.0):
    """A borda da webcam num lado: posição da linha, 'borda' (do quadro) ou None.

    1. A primeira linha (do rosto para fora) em que, logo além dela, a imagem mexe e logo
       aquém fica parada: ali a webcam acaba e o jogo começa.
    2. Sem movimento para decidir: a linha mais contínua (moldura); se nenhuma é bem
       contínua e a borda do quadro está ao alcance, a webcam encosta na borda.
    """
    linhas = [c for c in cand if perfil[c] >= CONTINUIDADE]
    for c in linhas:
        fora, dentro = mexe_fora(c), mexe_dentro(c)
        if fora > limite and fora > dentro * 2 + 1:
            return c
        if perfil[c] >= 0.9 and fora > max(dentro * 2.5, base + 1.5):
            return c                     # moldura forte com o lado de fora bem mais agitado que a webcam
    fortes = [c for c in linhas if perfil[c] >= 0.9]
    if borda_no_alcance and not fortes:
        return "borda"
    if fortes or linhas:
        grupo = fortes or linhas
        return max(grupo, key=lambda c: (round(float(perfil[c]), 2), grupo.index(c)))
    return "borda" if borda_no_alcance else None


def achar_webcam(quadros, rosto):
    """Retângulo normalizado [x, y, l, a] da webcam em volta do rosto, ou None."""
    if len(quadros) < 3 or not rosto:
        return None
    import cv2
    h0, w0 = quadros[0].shape[:2]
    esc = min(1.0, LARGURA_ANALISE / w0)
    cinzas = np.stack([cv2.resize(cv2.cvtColor(q, cv2.COLOR_BGR2GRAY), (int(w0 * esc), int(h0 * esc)))
                       .astype(np.int16) for q in quadros])
    n, h, w = cinzas.shape
    fx0, fy0 = int(rosto[0] * w), int(rosto[1] * h)
    fx1, fy1 = int((rosto[0] + rosto[2]) * w), int((rosto[1] + rosto[3]) * h)
    fw, fh = max(1, fx1 - fx0), max(1, fy1 - fy0)
    # bordas horizontais (mudança de cima para baixo) e verticais, em cada quadro
    gy = np.abs(np.diff(cinzas, axis=1)) > LIMIAR_BORDA          # n x (h-1) x w
    gx = np.abs(np.diff(cinzas, axis=2)) > LIMIAR_BORDA          # n x h x (w-1)
    # uma linha vale onde é contínua; a mediana entre os quadros fica só com o que não se mexe
    xa, xb = max(0, fx0 + fw // 6), min(w, fx1 - fw // 6)
    ya, yb = max(0, fy0 + fh // 6), min(h - 1, fy1 - fh // 6)
    linhas = np.median(gy[:, :, xa:xb].mean(axis=2), axis=0)    # (h-1,)
    colunas = np.median(gx[:, ya:yb, :].mean(axis=1), axis=0)   # (w-1,)
    # o quanto a imagem mexe com o tempo, pixel a pixel
    mexe = cinzas.std(axis=0)
    base = float(np.median(mexe[fy0:fy1, fx0:fx1]))
    limite = base * 2 + 2.5
    F0, F1 = 3, 12                      # faixa de 3 a 12 px de cada lado da linha

    def mh(a, b):
        a, b = max(0, a), min(h, b)
        return float(np.median(mexe[a:b, xa:xb])) if b > a else 0.0

    def mv(a, b):
        a, b = max(0, a), min(w, b)
        return float(np.median(mexe[ya:yb, a:b])) if b > a else 0.0

    folga = 2
    alcance = {"topo": int(fh * 2.8), "fundo": int(fh * 4.0), "esq": int(fw * 3.5), "dir": int(fw * 3.5)}
    topo = _escolher([p for p in range(fy0 - fh // 8, fy0 - alcance["topo"], -1) if 0 <= p < h - 1], linhas,
                     lambda p: mh(p - F1, p - F0 + 1), lambda p: mh(p + F0, p + F1), limite, fy0 - alcance["topo"] <= 2, base)
    fundo = _escolher([p for p in range(fy1 + fh // 8, fy1 + alcance["fundo"]) if 0 <= p < h - 1], linhas,
                      lambda p: mh(p + F0, p + F1), lambda p: mh(p - F1, p - F0 + 1), limite,
                      fy1 + alcance["fundo"] >= h - 3, base)
    esq = _escolher([p for p in range(fx0 - fw // 8, fx0 - alcance["esq"], -1) if 0 <= p < w - 1], colunas,
                    lambda p: mv(p - F1, p - F0 + 1), lambda p: mv(p + F0, p + F1), limite, fx0 - alcance["esq"] <= 2, base)
    dir_ = _escolher([p for p in range(fx1 + fw // 8, fx1 + alcance["dir"]) if 0 <= p < w - 1], colunas,
                     lambda p: mv(p + F0, p + F1), lambda p: mv(p - F1, p - F0 + 1), limite,
                     fx1 + alcance["dir"] >= w - 3, base)
    lados = [topo, fundo, esq, dir_]
    if sum(isinstance(v, (int, np.integer)) and not isinstance(v, bool) for v in lados) < 2:
        return None                    # sem moldura de webcam clara: fica o recorte justo no rosto

    def pos(v, inicio, borda, justo):
        if v == "borda":
            return borda
        if v is None:
            return justo                 # lado sem moldura: recorte justo em volta do rosto
        return v + 1 + folga if inicio else v - folga

    y0 = pos(topo, True, 0, max(0, fy0 - int(fh * 0.9)))
    y1 = pos(fundo, False, h, min(h, fy1 + int(fh * 1.3)))
    x0 = pos(esq, True, 0, max(0, fx0 - int(fw * 1.2)))
    x1 = pos(dir_, False, w, min(w, fx1 + int(fw * 1.2)))
    if x1 - x0 < fw * 1.3 or y1 - y0 < fh * 1.3:
        return None
    return [round(x0 / w, 4), round(y0 / h, 4), round((x1 - x0) / w, 4), round((y1 - y0) / h, 4)]


def analisar(entrada, dur, largura, altura, ini=0.0):
    """(rosto, webcam, formato) do vídeo, ou do trecho que começa em ``ini``. Sem o OpenCV: (None, None, 'cheio')."""
    try:
        import cv2  # noqa: F401
    except ImportError:
        return None, None, "cheio"
    quadros = _quadros(entrada, dur, ini=ini)
    rosto = _rosto(quadros) if quadros else None
    fmt = formato(largura, altura, rosto)
    cam = achar_webcam(quadros, rosto) if fmt == "live" else None
    return rosto, cam, fmt


def caixa_webcam(rosto, cam):
    """O retângulo da webcam a usar: o achado, ou um recorte justo no rosto."""
    if cam:
        return cam
    x, y, l, a = rosto
    x0, y0 = max(0.0, x - l * 1.1), max(0.0, y - a * 0.8)
    x1, y1 = min(1.0, x + l * 2.1), min(1.0, y + a * 2.1)
    return [x0, y0, x1 - x0, y1 - y0]


def dentro(caixa, aspecto, foco):
    """O maior recorte (x, y, l, a) com esse aspecto que cabe na caixa, centrado no foco (tudo em pixels)."""
    x, y, l, a = caixa
    if l / a > aspecto:
        na, nl = a, a * aspecto
    else:
        nl, na = l, l / aspecto
    cx = min(max(x, foco[0] - nl / 2), x + l - nl)
    cy = min(max(y, foco[1] - na * 0.45), y + a - na)
    return cx, cy, nl, na


def layout_live(sw, sh, rosto, cam, largura=1080, altura=1920):
    """Formato live: webcam em cima (só a webcam, no aspecto dela) e a tela embaixo.

    Devolve frações: cam_altura (da altura do short) e os recortes [x, y, l, a] do bruto
    para a webcam e para a tela.
    """
    cx, cy, cl, ca = caixa_webcam(rosto, cam)
    caixa = (cx * sw, cy * sh, cl * sw, ca * sh)
    foco = ((rosto[0] + rosto[2] / 2) * sw, (rosto[1] + rosto[3] / 2) * sh)
    alt_cam = min(0.5, max(0.28, (largura / (caixa[2] / caixa[3])) / altura))
    alt_cam = round(alt_cam * altura / 2) * 2 / altura
    rc = dentro(caixa, largura / (alt_cam * altura), foco)
    # a tela: a coluna do bruto no aspecto da parte de baixo, de preferência sem a webcam
    asp = largura / (altura * (1 - alt_cam))
    tl_, ta = min(sw, sh * asp), min(sh, sw / asp)
    tx = (sw - tl_) / 2
    c0, c1 = caixa[0], caixa[0] + caixa[2]
    if tx < c1 and tx + tl_ > c0:                       # a coluna do meio pega a webcam: foge dela se der
        margem = sw * 0.015                             # nem a moldura da webcam entra
        opcoes = [x for x in (c0 - margem - tl_, c1 + margem) if 0 <= x <= sw - tl_]
        if opcoes:
            tx = min(opcoes, key=lambda x: abs(x - tx))
    ty = (sh - ta) / 2
    return {"cam_altura": round(alt_cam, 4),
            "cam": [round(rc[0] / sw, 4), round(rc[1] / sh, 4), round(rc[2] / sw, 4), round(rc[3] / sh, 4)],
            "tela": [round(tx / sw, 4), round(ty / sh, 4), round(tl_ / sw, 4), round(ta / sh, 4)]}
