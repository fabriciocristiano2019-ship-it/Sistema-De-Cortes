"""Montagem dos Shorts no modelo escolhido pelo dono (19-nov-2026).

One format only, copied from the reference Short the owner sent (a gameplay
reaction with the streamer's webcam on top):

  com webcam   dark purple background with a magenta glow; the webcam in a
               card with rounded corners and a thin neon border on top
               (x 44-1036, y 84-716); the game full width and full height from
               the seam down (y 760-1920, sides cropped like any Short). The
               title (a torn red paper strip) sits on the seam - drawn by
               gaming/acabamento.py.
  sem webcam   the game fills the whole phone screen.

Pure ffmpeg plus two still images drawn once with PIL (background + neon
frame, and the rounded-corner mask). A sidecar <clip>.montagem.json tells the
finishing step where the title and captions go.
"""
import json
import os
import subprocess
import tempfile

from ffmpeg_utils import METADATA_SCRUB, QUALITY, audio_encode_args, video_encode_args

W, H = 1080, 1920
TOPO_SEGURO = 200          # platform UI over the top ~10%
BASE_SEGURA = 1420         # nothing important below this (Reels/TikTok UI)
CARTAO = (44, 84, 992, 632)   # webcam card: x, y, w, h
RAIO = 34
Y_JOGO = 760               # the game starts here when the webcam is on top
CAM_H = Y_JOGO             # kept for callers: height of the camera area


def _par(n):
    n = int(round(n))
    return n - (n % 2)


def geometria(src_w, src_h, cam=None):
    """Where things go on the 1080x1920 canvas."""
    if cam:
        x, y, w, h = CARTAO
        return {"tipo": "shorts_cam", "jogo": [Y_JOGO, H], "cam": [y, y + h],
                "titulo_y": Y_JOGO + 86, "legenda_base": BASE_SEGURA}
    return {"tipo": "shorts", "jogo": [0, H], "cam": None,
            "titulo_y": TOPO_SEGURO + 170, "legenda_base": BASE_SEGURA}


def desenhar_fundo(pasta):
    """Background + neon card frame (1080x1920) and the card's rounded mask."""
    from PIL import Image, ImageDraw, ImageFilter
    fundo = Image.new("RGB", (W, H), (20, 6, 30))
    d = ImageDraw.Draw(fundo)
    for yy in range(Y_JOGO + 40):
        t = yy / (Y_JOGO + 40)
        # deep purple at the top, a warmer magenta towards the seam
        d.line([(0, yy), (W, yy)], fill=(int(46 + 52 * t), int(10 + 8 * t), int(70 + 40 * t)))
    x, y, w, h = CARTAO
    brilho = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(brilho)
    bd.rounded_rectangle([x - 14, y - 14, x + w + 14, y + h + 14], RAIO + 12, fill=(214, 64, 255, 150))
    brilho = brilho.filter(ImageFilter.GaussianBlur(26))
    fundo = Image.alpha_composite(fundo.convert("RGBA"), brilho)
    d = ImageDraw.Draw(fundo)
    d.rounded_rectangle([x - 4, y - 4, x + w + 4, y + h + 4], RAIO + 4, outline=(250, 196, 255, 255), width=4)
    caminho_fundo = os.path.join(pasta, "fundo.png")
    fundo.convert("RGB").save(caminho_fundo)
    mascara = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mascara).rounded_rectangle([0, 0, w - 1, h - 1], RAIO, fill=255)
    caminho_mascara = os.path.join(pasta, "mascara.png")
    mascara.save(caminho_mascara)
    return caminho_fundo, caminho_mascara


# Rosto no centro do cartão (owner, 22-nov-2026): a big webcam with the
# streamer sitting to one side came out with the face pushed to the edge,
# because the card took the middle of the webcam rectangle. The card now
# frames the face itself: head and shoulders, the face slightly above the
# middle, never zoomed more than ZOOM_MAX (a webcam stream is soft already:
# more than 2x turns into mush) and never outside the webcam.
ZOOM_MAX = 1.6           # owner 23-nov: the face card looked soft at 2x
ALTURA_ROSTO = 3.0          # crop height = 3x the face height (head + shoulders)
ROSTO_Y = 0.42              # face centre at 42% of the card height (headroom)


def _rostos(video, cam, amostras=6):
    """Face boxes (source pixels) found inside the webcam on a few frames."""
    import cv2
    x, y, w, h = (int(v) for v in cam)
    cap = cv2.VideoCapture(video)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    achados = []
    try:
        for i in range(amostras):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int((i + 0.5) * total / amostras))
            ok, frame = cap.read()
            if not ok:
                continue
            regiao = frame[y:y + h, x:x + w]
            if regiao.size == 0:
                continue
            # A small face inside the webcam is easier to find a bit bigger.
            fator = 2.0 if w < 640 else 1.0
            if fator != 1.0:
                regiao = cv2.resize(regiao, None, fx=fator, fy=fator, interpolation=cv2.INTER_CUBIC)
            rostos = _detectar(regiao)
            if rostos:
                fx, fy, fw, fh = max(rostos, key=lambda r: r[2] * r[3])
                achados.append((x + fx / fator, y + fy / fator, fw / fator, fh / fator))
    finally:
        cap.release()
    return achados


def _detectar(imagem):
    """Face boxes (x, y, w, h) in an image: MediaPipe, the detector the rest
    of the pipeline uses."""
    try:
        import screencast_layout
        return [tuple(c["box"]) for c in screencast_layout.detect_faces_full_res(imagem)
                if c["box"][2] > 8 and c["box"][3] > 8]
    except Exception:  # noqa: BLE001 - no detector: the card keeps the whole webcam
        return []


def enquadrar_rosto(cam, rostos, card=(CARTAO[2], CARTAO[3]), zoom_max=ZOOM_MAX):
    """Crop (x, y, w, h) inside the webcam with the face in the middle, or None.

    Pure geometry, so it is unit-tested: needs most samples to agree (a face
    on a poster in the background must not win) and uses their median.
    """
    if len(rostos) < 2:
        return None
    import statistics
    cx0, cy0, cw0, ch0 = (float(v) for v in cam)
    fx = statistics.median(r[0] + r[2] / 2 for r in rostos)
    fy = statistics.median(r[1] + r[3] / 2 for r in rostos)
    fh = statistics.median(r[3] for r in rostos)
    perto = [r for r in rostos if abs(r[0] + r[2] / 2 - fx) <= max(fh, cw0 * 0.08)]
    if len(perto) < max(2, len(rostos) * 0.6):
        return None
    aspecto = card[0] / card[1]
    w = fh * ALTURA_ROSTO * aspecto                   # head and shoulders
    # A face near the webcam's edge can only be centred by a tighter crop:
    # the widest crop that still has the face in the middle.
    w_centro = 2 * min(fx - cx0, cx0 + cw0 - fx)
    w = min(w, max(w_centro, 1.0))
    w_min = min(cw0, card[0] / zoom_max)            # quality: zoom at most zoom_max
    w = max(w, w_min)
    h = w / aspecto
    if w > cw0:
        w, h = cw0, cw0 / aspecto
    if h > ch0:
        h, w = ch0, ch0 * aspecto
    x = min(max(fx - w / 2, cx0), cx0 + cw0 - w)
    y = min(max(fy - h * ROSTO_Y, cy0), cy0 + ch0 - h)
    # Even numbers that stay INSIDE the webcam: rounding outwards showed a
    # one-pixel line of the game on the card's edge.
    import math
    x2, y2 = math.ceil(x / 2) * 2, math.ceil(y / 2) * 2
    w2 = int(min(w, cx0 + cw0 - x2) // 2 * 2)
    h2 = int(min(h, cy0 + ch0 - y2) // 2 * 2)
    return (int(x2), int(y2), w2, h2)


def area_de_busca(cam, src_w, src_h):
    """Where to look for the streamer's face: the estimated webcam box is
    grown from the face towards the corner and can miss the face entirely
    (a webcam 640 wide came back as the 238 px in the very corner), so look
    one box-size around it."""
    x, y, w, h = (int(v) for v in cam)
    mx, my = max(w, src_w // 4), max(h, src_h // 4)
    x0, y0 = max(0, x - mx), max(0, y - my)
    x1, y1 = min(src_w, x + w + mx), min(src_h, y + h + my)
    return (x0, y0, x1 - x0, y1 - y0)


def _borda(perfil, de, ate):
    """Index in [de, ate) of the strongest straight edge in a gradient
    profile, or None when nothing stands out (no composited border there)."""
    import numpy as np
    de, ate = max(0, int(de)), min(len(perfil), int(ate))
    if ate - de < 3:
        return None
    trecho = perfil[de:ate]
    i = int(np.argmax(trecho))
    base = float(np.median(perfil)) + 1e-6
    return de + i if trecho[i] >= 4.0 * base and trecho[i] >= 12 else None


def bordas_da_webcam(video, cam, rostos, src_w, src_h, amostras=4):
    """The real webcam rectangle, from its straight composited border.

    A webcam pasted on the game leaves a hard straight line all along its
    edge; the game's own edges come and go. Per column (and per row), the
    MEDIAN gradient over the webcam's height (width) and over a few frames
    keeps only lines that run the whole way. Returns None when no border is
    found (the caller then widens around the face instead)."""
    import cv2
    import numpy as np
    import statistics
    fx = statistics.median(r[0] for r in rostos)
    fy = statistics.median(r[1] for r in rostos)
    fw = statistics.median(r[2] for r in rostos)
    fh = statistics.median(r[3] for r in rostos)
    direita = fx + fw / 2 >= src_w / 2
    baixo = fy + fh / 2 >= src_h / 2
    cap = cv2.VideoCapture(video)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    gx, gy = [], []
    try:
        for i in range(amostras):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int((i + 0.5) * total / amostras))
            ok, frame = cap.read()
            if not ok:
                continue
            g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
            r0, r1 = int(max(0, fy)), int(min(src_h, fy + fh * 1.6))      # rows the face spans
            c0, c1 = int(max(0, fx)), int(min(src_w, fx + fw))
            gx.append(np.median(np.abs(np.diff(g[r0:r1, :], axis=1)), axis=0))
            gy.append(np.median(np.abs(np.diff(g[:, c0:c1], axis=0)), axis=1))
    finally:
        cap.release()
    if not gx:
        return None
    px, py = np.median(np.array(gx), axis=0), np.median(np.array(gy), axis=0)
    if direita:
        e = _borda(px, fx - fw * 3, fx - fw * 0.15)
        x0, x1 = (e + 1 if e is not None else None), src_w
    else:
        e = _borda(px, fx + fw * 1.15, fx + fw * 4)
        x0, x1 = 0, (e + 1 if e is not None else None)
    if baixo:
        e = _borda(py, fy - fh * 2, fy - fh * 0.15)
        y0, y1 = (e + 1 if e is not None else None), src_h
    else:
        e = _borda(py, fy + fh * 1.5, fy + fh * 5)
        y0, y1 = 0, (e + 1 if e is not None else None)
    if None in (x0, x1):
        return None
    if y0 is None or y1 is None:                      # vertical border not found: keep the box's
        y0, y1 = (cam[1], src_h) if baixo else (0, cam[1] + cam[3])
    return (int(x0), int(y0), int(x1 - x0), int(y1 - y0))


def webcam_com_rosto(cam, rostos, src_w, src_h):
    """The webcam rectangle widened to hold the face found near it."""
    import statistics
    x, y, w, h = (float(v) for v in cam)
    fx = statistics.median(r[0] for r in rostos)
    fy = statistics.median(r[1] for r in rostos)
    fw = statistics.median(r[2] for r in rostos)
    fh = statistics.median(r[3] for r in rostos)
    # Head and shoulders around the face (a webcam frames at least that).
    ax0, ay0 = fx - fw * 1.6, fy - fh * 0.9
    ax1, ay1 = fx + fw * 2.6, fy + fh * 3.0
    x0, y0 = max(0.0, min(x, ax0)), max(0.0, min(y, ay0))
    x1, y1 = min(float(src_w), max(x + w, ax1)), min(float(src_h), max(y + h, ay1))
    return (int(x0), int(y0), int(x1 - x0), int(y1 - y0))


def corte_do_jogo(src_w, src_h, jogo_h, webcam):
    """Left edge (in the scaled game) of the game window under the card.

    The game band shows only part of the 16:9 frame; centred, it caught a big
    webcam and the streamer's face showed twice. Slide away from the webcam,
    as far as needed and never so far that the middle of the screen (where
    the action is) leaves the window."""
    escala = jogo_h / src_h
    sw = max(W, int(round(src_w * escala)))
    x = (sw - W) / 2
    if webcam:
        cx, _cy, cw, _ch = webcam
        esq, dir_ = cx * escala, (cx + cw) * escala
        meio = sw / 2
        if (esq + dir_) / 2 >= meio:          # webcam on the right: end before it
            x = min(x, esq - W)
            x = max(x, meio - W + 40, 0)
        else:                                 # webcam on the left: start after it
            x = max(x, dir_)
            x = min(x, meio - 40, sw - W)
    return int(max(0, min(x, sw - W)) // 2 * 2)


def filtergraph(src_w, src_h, cam=None, webcam=None):
    """ffmpeg filter_complex; inputs: 0 video, 1 background, 2 card mask. Output [v].

    cam is the crop shown in the card (the face); webcam is the whole webcam
    rectangle, which the game window below avoids (defaults to cam)."""
    g = geometria(src_w, src_h, cam)
    if not cam:
        return (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1[v]", g)
    x, y, w, h = (int(v) for v in cam)
    cx, cy, cw, ch = CARTAO
    jogo_h = H - Y_JOGO
    partes = [
        "[0:v]split[a][b]",
        f"[a]scale={W}:{jogo_h}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={W}:{jogo_h}:{corte_do_jogo(src_w, src_h, jogo_h, webcam or cam)}:0[jogo]",
        f"[b]crop={w}:{h}:{x}:{y},hqdn3d=1.2:1.2:4:4,scale={cw}:{ch}:force_original_aspect_ratio=increase:flags=lanczos,crop={cw}:{ch},"
        # Webcam streams are compressed and soft: clean the blocks a little
        # BEFORE enlarging (or they get enlarged too), then sharpen after.
        "unsharp=5:5:0.8:5:5:0,format=rgba[cam]",
        "[2:v]format=gray[masc]",
        "[cam][masc]alphamerge[camr]",
        f"[1:v][jogo]overlay=0:{Y_JOGO}:shortest=1[c1]",
        f"[c1][camr]overlay={cx}:{cy}:shortest=1,setsar=1[v]",
    ]
    return ";".join(partes), g


def _dimensoes(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height", "-of", "csv=p=0", path],
                         capture_output=True, text=True, timeout=60).stdout.strip()
    w, h = out.split(",")[:2]
    return int(w), int(h)


def caixa_da_camera(src_w, src_h):
    """INSET_BOX="x,y,w,h" (fractions) -> pixel box, or None."""
    raw = (os.environ.get("INSET_BOX") or "").strip()
    if not raw:
        return None
    try:
        fx, fy, fw, fh = (float(v) for v in raw.split(","))
    except ValueError:
        return None
    if not (0 <= fx < 1 and 0 <= fy < 1 and 0 < fw <= 1 and 0 < fh <= 1):
        return None
    x, y = _par(fx * src_w), _par(fy * src_h)
    w, h = _par(min(fw, 1 - fx) * src_w), _par(min(fh, 1 - fy) * src_h)
    return (x, y, w, h) if w >= 32 and h >= 32 else None


def lado(path):
    return path + ".montagem.json"


def ler(clip_path):
    try:
        with open(lado(clip_path), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _encode_alta():
    """Encode args for the montage: it is re-encoded twice more downstream
    (opening and captions), so it starts from a higher quality (CRF 16)."""
    args = list(video_encode_args(QUALITY))
    if "-crf" in args:
        args[args.index("-crf") + 1] = "16"
    return args


MODOS_CAM = ("rosto", "inteira")


def render(input_video, output_video, cam=None, modo_cam="rosto"):
    """Render the montage. Returns True on success.

    modo_cam: "rosto" frames the streamer's face in the card (default);
    "inteira" shows the whole webcam (less zoom, the sharpest option)."""
    src_w, src_h = _dimensoes(input_video)
    webcam = cam
    if cam:
        rostos = _rostos(input_video, area_de_busca(cam, src_w, src_h))
        if len(rostos) >= 2:
            webcam = (bordas_da_webcam(input_video, cam, rostos, src_w, src_h)
                      or webcam_com_rosto(cam, rostos, src_w, src_h))
        rosto = enquadrar_rosto(webcam, rostos) if modo_cam == "rosto" else None
        if modo_cam == "inteira" and webcam:
            print("   📷 Webcam inteira no cartão (sem zoom no rosto, imagem mais nítida).")
            cam = webcam
        if rosto:
            zoom = CARTAO[2] / rosto[2]
            print(f"   📷 Rosto centralizado no cartão da webcam (zoom {zoom:.1f}x).")
            cam = rosto
    graph, g = filtergraph(src_w, src_h, cam, webcam)
    with tempfile.TemporaryDirectory() as tmp:
        entradas = ["-i", input_video]
        if cam:
            fundo, mascara = desenhar_fundo(tmp)
            entradas += ["-loop", "1", "-i", fundo, "-loop", "1", "-i", mascara]
        cmd = ["ffmpeg", "-y", "-loglevel", "error", *entradas,
               "-filter_complex", graph, "-map", "[v]", "-map", "0:a:0?", "-shortest",
               *_encode_alta(), "-pix_fmt", "yuv420p", *audio_encode_args(),
               *METADATA_SCRUB, "-movflags", "+faststart", output_video]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if r.returncode != 0:
        print(f"   ⚠️ Montagem falhou: {r.stderr[-400:]}")
        return False
    with open(lado(output_video), "w", encoding="utf-8") as f:
        json.dump(g, f)
    print(f"   🎞️ Montagem {g['tipo']}: "
          + ("webcam no cartão em cima, jogo em tela cheia embaixo" if cam else "jogo em tela cheia"))
    return True
