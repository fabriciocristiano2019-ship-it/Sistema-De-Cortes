"""O recorte do jogo acompanha a ação (vídeo de live: webcam em cima, jogo embaixo).

O vídeo é deitado e o short é em pé: só uma fatia do jogo aparece. Antes ela ficava parada o corte inteiro, e o carro
que vinha pelo canto sumia. Aqui o sistema olha 4 quadros por segundo, vê em que parte da tela as coisas se mexem e
leva a fatia para lá.

* Virar a câmera do jogo mexe a tela inteira: esse movimento é descontado, e o mostrador parado (mapa, vida) também.
* Ação espalhada, ou no meio, não move nada: o personagem quase sempre está no centro.
* Sem ficar balançando: só vai se ganhar bastante, fica pelo menos ``PARADO`` segundos e desliza suave. Num corte seco,
  a imagem já pula, então a fatia pula junto.
"""
import numpy as np

QPS = 4                       # quadros por segundo analisados
LARG, ALT = 320, 180
GANHO = 0.18                  # quanto a mais do movimento a fatia nova tem que mostrar para valer a mudança
PARADO = 2.0
DESLIZE = 0.7
MEXE = 14                     # diferença de brilho que conta como movimento


def limites(tela, cam, margem=0.015):
    """(menor x, maior x) da fatia, em fração da largura, sem a webcam entrar nela. Iguais = não há para onde ir."""
    x, l = tela[0], tela[2]
    a, b = 0.0, 1.0 - l
    if cam:
        c0, c1 = cam[0], cam[0] + cam[2]
        if x + l <= c0 + 1e-3:
            b = max(x, c0 - margem - l)                 # a webcam está à direita da fatia
        elif x >= c1 - 1e-3:
            a = min(x, c1 + margem)
        else:
            return x, x                                 # a webcam já aparece na fatia: mexer só pioraria
    return (a, b) if b - a > 0.02 and a - 1e-3 <= x <= b + 1e-3 else (x, x)


def movimento(entrada, ini, dur, cam=None):
    """Quanto cada coluna da tela se mexe, a cada 1/QPS s: matriz (quadros, LARG). Vazia se não der para ler."""
    import cv2

    from . import ffmpeg
    r = ffmpeg.rodar(["-ss", f"{ini:.3f}", "-t", f"{dur:.3f}", "-i", entrada, "-an", "-vf",
                      f"fps={QPS}:start_time=0,scale={LARG}:{ALT}:flags=area,format=gray", "-f", "rawvideo", "-"], timeout=600)
    q = np.frombuffer(r.stdout, np.uint8)
    q = q[: q.size // (LARG * ALT) * LARG * ALT].reshape(-1, ALT, LARG)
    if len(q) < 2:
        return np.zeros((0, LARG), np.float32)
    vale = np.ones((ALT, LARG), np.float32)
    vale[: ALT // 20] = vale[-ALT // 20:] = 0
    if cam:
        x, y, l, a = cam
        vale[max(0, int(y * ALT) - 2):int((y + a) * ALT) + 3, max(0, int(x * LARG) - 2):int((x + l) * LARG) + 3] = 0
    out = np.zeros((len(q), LARG), np.float32)
    janela = cv2.createHanningWindow((LARG, ALT), cv2.CV_32F)
    antes = cv2.GaussianBlur(q[0].astype(np.float32), (5, 5), 0)
    for k in range(1, len(q)):
        agora = cv2.GaussianBlur(q[k].astype(np.float32), (5, 5), 0)
        (dx, dy), certeza = cv2.phaseCorrelate(antes, agora, janela)
        parado = np.abs(agora - antes)
        if certeza > 0.08 and abs(dx) + abs(dy) > 0.4:                 # a câmera virou: desconta
            seguido = cv2.warpAffine(antes, np.float32([[1, 0, dx], [0, 1, dy]]), (LARG, ALT), borderMode=cv2.BORDER_REPLICATE)
            parado = np.minimum(parado, np.abs(agora - seguido))
        out[k] = (np.maximum(0, parado - MEXE) * vale).sum(axis=0)
        antes = agora
    out[0] = out[1]
    mudou = out.sum(axis=1)                                            # tela inteira trocou (menu, clarão): não diz nada
    out[mudou > max(1.0, np.median(mudou)) * 12] = 0
    return out


def caminho(mexe, regioes, x0, larg, faixa):
    """[[segundo do vídeo final, x], ...]: onde a fatia está em cada momento. Uma posição só = parada o corte todo.

    ``regioes`` são os trechos do bruto que ficam; ``x0`` a posição de sempre; ``larg`` a largura da fatia.
    """
    a, b = faixa
    if len(mexe) < QPS or b - a < 0.02:
        return [[0.0, round(x0, 4)]]
    pos = np.unique(np.concatenate([np.linspace(a, b, 25), [x0]]))
    soma = np.concatenate([np.zeros((len(mexe), 1)), np.cumsum(mexe, axis=1)], axis=1)
    w = max(1, int(round(larg * LARG)))
    esq = np.minimum((pos * LARG).round().astype(int), LARG - w)
    borda = w // 6                                                     # no miolo da fatia vale mais do que raspando na borda
    dentro = 0.6 * (soma[:, esq + w] - soma[:, esq]) + 0.4 * (soma[:, esq + w - borda] - soma[:, esq + borda])
    total = soma[:, -1]
    fundo = max(1.0, float(np.percentile(total, 20)))
    longe = 0.10 * np.abs(pos - x0) / max(1e-6, max(x0 - a, b - x0))   # na dúvida, perto do centro

    def notas(t, volta=1.0):
        """Parte do movimento que cada posição mostra em volta do segundo ``t`` do bruto."""
        k0, k1 = max(0, int((t - volta) * QPS)), min(len(mexe), int((t + volta) * QPS) + 1)
        tot = total[k0:k1].sum()
        if k1 <= k0 or tot < fundo * (k1 - k0) * 0.5 or tot < 40 * (k1 - k0):
            return None                                                # quase nada se mexe: fica onde está
        return dentro[k0:k1].sum(axis=0) / tot - longe

    onde, pontos, ultimo, saida = float(x0), [[0.0, float(x0)]], -PARADO, 0.0

    def valor(n, x):
        return float(np.interp(x, pos, n))

    for r, (ini, fim) in enumerate(regioes):
        dura, t = fim - ini, 0.0
        while t < dura:
            seco = t == 0.0
            agora = saida + t
            if (seco or agora - ultimo >= PARADO) and (dura - t >= (0.8 if seco else DESLIZE + 0.8)):
                # no corte seco olha o que vem; no meio do trecho, um pouco à frente para chegar junto com a ação
                n = notas(ini + t + (0.6 if seco else 0.5), 0.6 if seco else 0.9)
                if n is not None:
                    x = float(pos[int(np.argmax(n))])
                    if valor(n, x) - valor(n, onde) >= GANHO and abs(x - onde) >= 0.03:
                        if seco and r == 0:
                            pontos = [[0.0, x]]
                        elif seco:
                            pontos += [[agora, onde], [agora, x]]
                        else:
                            pontos += [[agora, onde], [agora + DESLIZE, x]]
                        onde, ultimo = x, agora + (0.0 if seco else DESLIZE)
            t += 1.0 / QPS
        saida += dura
    return [[round(t, 3), round(x, 4)] for t, x in pontos]


def expressao(pontos, sw, larg_px):
    """O x do recorte (em pixels) para o filtro ``crop`` do FFmpeg, em função do tempo."""
    def px(x):
        return min(max(0, int(round(x * sw))), sw - larg_px)

    partes = [str(px(pontos[0][1]))]
    for (t0, x0), (t1, x1) in zip(pontos, pontos[1:]):
        d = px(x1) - px(x0)
        if not d:
            continue
        if t1 - t0 < 0.001:
            partes.append(f"({d})*gte(t,{t1 - 0.004:.3f})")
        else:
            p = f"clip((t-{t0:.3f})/{t1 - t0:.3f},0,1)"
            partes.append(f"({d})*{p}*{p}*(3-2*{p})")
    return "+".join(partes)


def planejar(tl):
    """Põe em ``apresentador.live.caminho`` por onde a fatia do jogo passa. Devolve quantas vezes ela muda de lugar."""
    live, fonte = tl["apresentador"].get("live"), tl["fontes"]["principal"]
    if not live or not tl["cortes"]:
        return 0
    live.pop("caminho", None)
    cam = tl["apresentador"].get("webcam") or live["cam"]
    faixa = limites(live["tela"], cam)
    if faixa[1] - faixa[0] < 0.02:
        return 0
    mexe = movimento(fonte["caminho"], fonte.get("inicio", 0.0), fonte["duracao"], cam)
    pontos = caminho(mexe, tl["cortes"], live["tela"][0], live["tela"][2], faixa)
    if len(pontos) == 1 and abs(pontos[0][1] - live["tela"][0]) < 0.001:
        return 0
    live["caminho"] = pontos
    return max(1, len(pontos) // 2)
