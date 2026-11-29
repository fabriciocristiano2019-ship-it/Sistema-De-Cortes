"""Ajudantes de texto em português: normalizar, palavras vazias, palavras-chave, frases."""
import re
import unicodedata
from collections import Counter

PARADAS = set("""
a o as os um uma uns umas de da do das dos em na no nas nos por para pra pro com sem sob sobre entre
e ou mas que se como quando onde porque pois já ainda também só muito muita muitos muitas mais menos
eu tu ele ela nós vós eles elas você vocês me te se nos lhe lhes meu minha seu sua nosso nossa isso isto
aquilo esse essa este esta aquele aquela ser estar ter haver fazer ir vai vou foi era é são está estão
tem têm tinha ter teve faz fez cada todo toda todos todas tudo nada algo alguém aqui ali lá então assim
bem até depois antes agora hoje ontem sempre nunca não sim ao aos à às pelo pela pelos pelas num numa
desse dessa deste desta nesse nessa neste nesta daqui disso disto né tá pra gente coisa coisas vez
the and to of in is it you that
""".split())

# palavras que dão um bom selo: dinheiro, tempo, números, extremos
FORTES = set("""
dinheiro grátis gratis lucro mesa horas minutos segundos dias anos milhões mil reais dólares
nunca sempre erro errado certo segredo melhor pior único rápido fácil difícil incrível
ia inteligência artificial pronto final agora hoje grátis viral
""".split())
NEGATIVAS = set("lixo erro errado nunca pare pior horrível prejuízo golpe mentira".split())
CTA = set("comenta comente segue siga link clica clique compartilha compartilhe salva salve inscreva".split())
MARCADORES = ("então", "mas", "agora", "primeiro", "segundo", "depois", "por isso", "olha", "e no final",
              "se você", "hoje", "porque", "só que", "comenta")


def normalizar(t):
    t = unicodedata.normalize("NFKD", str(t).lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def raiz(palavra):
    """Rough stem: accents off, plural off, first 5 letters (relógio ~ relogios)."""
    p = normalizar(palavra)
    if len(p) > 4 and p.endswith("s"):
        p = p[:-1]
    return p[:5]


def limpar_palavra(p):
    return re.sub(r"^[^\wÀ-ÿ]+|[^\wÀ-ÿ]+$", "", p)


def conteudo(p):
    n = normalizar(limpar_palavra(p))
    return bool(n) and n not in {normalizar(x) for x in PARADAS} and (len(n) >= 4 or n.isdigit() or n == "ia")


def palavras_chave(textos, n=4):
    cont = Counter()
    original = {}
    for t in textos:
        for p in str(t).split():
            if conteudo(p):
                k = raiz(p)
                norm = normalizar(limpar_palavra(p))
                cont[k] += 1 + (1.5 if norm in FORTES else 0) + min(len(norm), 12) / 12
                original.setdefault(k, limpar_palavra(p))
    return [original[k] for k, _ in cont.most_common(n)]


def frases(palavras, pausa=0.7):
    """Agrupa palavras com tempo em frases (pontuação ou uma pausa longa fecha a frase)."""
    out, atual = [], []
    for i, w in enumerate(palavras):
        if atual and w["i"] - atual[-1]["f"] > pausa:
            out.append(atual)
            atual = []
        atual.append({**w, "idx": i})
        if re.search(r"[.!?…]$", w["p"]):
            out.append(atual)
            atual = []
    if atual:
        out.append(atual)
    return [{"id": f"f{k + 1}", "i": ws[0]["i"], "f": ws[-1]["f"], "texto": " ".join(w["p"] for w in ws),
             "palavras": ws} for k, ws in enumerate(out)]


def comeca_com_marcador(texto):
    t = texto.lower().strip()
    return any(t.startswith(m) for m in MARCADORES)
