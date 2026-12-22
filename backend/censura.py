"""Palavrão: fora dos textos para postar, com bip na voz e com asteriscos na legenda.

Duas listas, porque o cuidado é diferente:

* ``tem_palavrao``  para título, descrição e hashtags. Na dúvida, recusa (sempre dá para
                    escrever de outro jeito).
* ``falado``        para a voz e a legenda. Só palavrão de verdade: palavra que também é usada no
                    sentido comum ("rola", "porrada", "piranha") não ganha bip.

O YouTube limita vídeo com linguagem obscena (restrição de idade: não aparece para menor de 18
nem para quem não fez login), por isso o corte já sai limpo.
"""
import re

from . import texto

# Regra do dono: nada de palavrão no título, na descrição nem nas hashtags (regras do Instagram
# e do YouTube). Comparado sem acento e em minúsculas; pega também palavras que começam assim.
PALAVROES = ("porra", "caralh", "carai", "krl", "merda", "bosta", "foda", "fode", "fodi", "fudeu", "fuder", "foder",
             "puta", "puto", "putaria", "cu", "cuzao", "buceta", "boceta", "pica", "piroca", "rola", "cacete",
             "viado", "arrombad", "desgraca", "otario", "babaca", "vagabund", "piranha", "corno", "fdp", "pqp",
             "vsf", "tnc", "vtnc", "cacet", "bct", "prr", "mlk do caralho", "fuck", "shit", "bitch")
_CURTOS = {"cu", "krl", "fdp", "pqp", "vsf", "tnc", "vtnc", "bct", "prr", "rola", "pica", "puto", "puta"}

# Na voz: palavra inteira, ou começo de palavra quando termina em *
FALADOS = ("porra", "porras", "porrinha", "caralh*", "karalh*", "carai", "caraio", "krl", "merda", "merdas", "merdinha",
           "bosta", "bostas", "foda", "fodas", "fodase", "fode", "foder", "fodeu", "fodi", "fodid*", "fodend*", "fodast*",
           "fude", "fudeu", "fuder", "fudid*", "fudend*", "puta", "putas", "puto", "putos", "putaria*", "putinh*",
           "cu", "cuzao", "cuzoes", "cuzinho", "buceta*", "boceta*", "piroca*", "punhet*", "xoxota*", "cacete",
           "viado", "viados", "viadinh*", "viadagem", "arrombad*", "fdp", "pqp", "vsf", "vtnc", "tnc",
           "fuck*", "motherfuck*", "shit*", "bullshit", "bitch*")
_INTEIRAS = {p for p in FALADOS if not p.endswith("*")}
_COMECOS = tuple(p[:-1] for p in FALADOS if p.endswith("*"))
FOLGA = 0.06               # segundos de bip a mais de cada lado: o tempo da palavra na transcrição não é exato
FOLGA_LIVRE = 0.14         # quando não tem outra palavra colada


def tem_palavrao(t):
    """True se o texto tem palavrão (palavra inteira para os curtos, começo de palavra para os outros)."""
    for w in re.findall(r"[a-z0-9]+", texto.normalizar(str(t or ""))):
        for ruim in PALAVROES:
            if (w == ruim) if ruim in _CURTOS else w.startswith(ruim):
                return True
    return falado(t or "")


def _falado(pedaco):
    n = texto.normalizar(pedaco)
    return n in _INTEIRAS or n.startswith(_COMECOS)


def falado(palavra):
    """True se a palavra da fala precisa de bip."""
    return any(_falado(p) for p in re.findall(r"[^\W_]+", str(palavra)))


def mascarar(t):
    """'Que porra é essa?' -> 'Que p*** é essa?' (só a primeira letra fica)."""
    return re.sub(r"[^\W_]+", lambda m: m.group()[0] + "***" if _falado(m.group()) else m.group(), str(t))


def bips(palavras, dur=None):
    """[[ini, fim], ...] de cada palavrão, com folga dos dois lados e sem engolir as palavras vizinhas."""
    out = []
    for k, w in enumerate(palavras):
        if not falado(w["p"]):
            continue
        antes = palavras[k - 1]["f"] if k else 0.0
        depois = palavras[k + 1]["i"] if k + 1 < len(palavras) else w["f"] + 1.0
        a = min(w["i"] - FOLGA, max(antes, w["i"] - FOLGA_LIVRE))
        b = max(w["f"] + FOLGA, min(depois, w["f"] + FOLGA_LIVRE))
        a, b = max(0.0, a), min(dur or b, b)
        if out and a <= out[-1][1] + 0.05:
            out[-1][1] = round(max(b, out[-1][1]), 3)
        else:
            out.append([round(a, 3), round(b, 3)])
    return out
