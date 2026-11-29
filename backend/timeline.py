"""The project model: project.json (what the user asks for) and timeline.json
(the edit the agents build, shared by the web studio and the final render).

Time on the timeline is OUTPUT time, after the silences are cut. The
``cortes`` list maps it back to the raw video: each kept region of the source
lands contiguously on the output.
"""
import copy
import json
import os
import re
import unicodedata
from pathlib import Path

from . import config

FAIXAS = [
    # id, label, kind, color (also the color of the agent that fills it)
    ("cenas", "Vídeo / Cenas", "video", "#3ddc97"),
    ("apresentador", "Apresentador / Webcam", "overlay", "#9b7bff"),
    ("legendas", "Legendas", "texto", "#ffd23f"),
    ("destaques", "Destaques / Efeitos", "fx", "#4ea8ff"),
    ("audio", "Música / Áudio", "audio", "#ff9f43"),
]

PROJETO_PADRAO = {
    "nome": "Meu vídeo",
    "entrada": "input/video.mp4",
    "pasta_broll": "input/broll",
    "pasta_musica": "input/music",
    "idioma": "pt",
    "duracao_alvo": None,          # seconds; None keeps every part, only cuts silences
    "cortar_silencios": True,
    "silencio_min": 0.45,          # pauses longer than this are cut
    "cortes": {"quantidade": 1, "duracao": 45},   # >1: A.I.D.A. picks this many shorts from a long video
    "respiro": 0.12,               # padding kept around speech
    "estilo": {
        "legenda": "bloco",        # bloco | impacto | neon | limpo
        "cor": "natural",          # natural | quente | frio | vibrante | pb
        "palavras_por_legenda": 3,
        "maiusculas": True,
        "barra_progresso": True,
        "titulo_abertura": True,
    },
    "audio": {
        "voz_db": 0.0,
        "musica_db": -16.0,
        "ducking": True,
        "loudnorm": True,
        "alvo_lufs": -14.0,
        "efeitos_db": -8.0,
        "trilha": "auto",          # auto (input/music, then composed) | gerada | openverse:<palavras>
    },
    "apresentador": {
        "rosto": None,             # [x, y, w, h] normalized; None = detect / center
        "pip_canto": "superior-direito",
    },
    "render": {"qualidade": "alta"},   # rapida | alta
}


def slug(texto):
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()
    return t[:48] or "projeto"


def _mesclar(base, novo):
    out = copy.deepcopy(base)
    for k, v in (novo or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _mesclar(out[k], v)
        else:
            out[k] = v
    return out


def carregar_projeto(caminho=None):
    caminho = Path(caminho or config.PROJETO_PADRAO)
    dados = {}
    if caminho.exists():
        dados = json.loads(caminho.read_text(encoding="utf-8") or "{}")
    return _mesclar(PROJETO_PADRAO, dados)


def salvar_json(caminho, dados):
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, caminho)


def ler_json(caminho, padrao=None):
    try:
        return json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


# --------------------------------------------------------------------------- #
# Cut map: source time <-> output time
# --------------------------------------------------------------------------- #
class Cortes:
    """Kept regions of the source, in order: [(src_ini, src_fim), ...]."""

    def __init__(self, regioes):
        self.regioes = [(float(a), float(b)) for a, b in regioes if b > a]
        self.inicios = []
        acc = 0.0
        for a, b in self.regioes:
            self.inicios.append(acc)
            acc += b - a
        self.duracao = acc

    def para_saida(self, t_src):
        """Output time of a source instant, or None if it was cut."""
        for (a, b), o in zip(self.regioes, self.inicios):
            if a - 1e-6 <= t_src <= b + 1e-6:
                return o + (min(max(t_src, a), b) - a)
        return None

    def para_saida_proximo(self, t_src):
        """Like para_saida but snaps a cut instant to the nearest kept edge."""
        melhor, dist = 0.0, None
        for (a, b), o in zip(self.regioes, self.inicios):
            if a <= t_src <= b:
                return o + (t_src - a)
            for borda, saida in ((a, o), (b, o + (b - a))):
                d = abs(t_src - borda)
                if dist is None or d < dist:
                    melhor, dist = saida, d
        return melhor

    def para_fonte(self, t_out):
        for (a, b), o in zip(self.regioes, self.inicios):
            if o - 1e-6 <= t_out <= o + (b - a) + 1e-6:
                return a + (t_out - o)
        if self.regioes:
            a, b = self.regioes[-1]
            return b
        return 0.0

    def clipes(self):
        """The kept regions as apresentador clips (output time + source in-point)."""
        out = []
        for i, ((a, b), o) in enumerate(zip(self.regioes, self.inicios)):
            out.append({"id": f"a{i + 1}", "inicio": round(o, 3), "fim": round(o + (b - a), 3),
                        "fonte_in": round(a, 3), "fonte": "principal"})
        return out


# --------------------------------------------------------------------------- #
# Timeline document
# --------------------------------------------------------------------------- #
def novo_timeline(projeto, fonte):
    return {
        "versao": 1,
        "projeto": {
            "nome": projeto["nome"],
            "largura": config.LARGURA, "altura": config.ALTURA, "fps": config.FPS,
            "duracao": 0.0,
        },
        "fontes": {"principal": fonte, "broll": [], "musica": None},
        "transcricao": {"idioma": projeto.get("idioma", "pt"), "palavras": [], "origem": None},
        "roteiro": {"titulo": "", "gancho": "", "secoes": []},
        "cortes": [],
        "faixas": [{"id": i, "label": l, "tipo": k, "cor": c, "clipes": []} for i, l, k, c in FAIXAS],
        "ondas": {},
        "estilo": copy.deepcopy(projeto["estilo"]),
        "audio": copy.deepcopy(projeto["audio"]),
        "apresentador": copy.deepcopy(projeto["apresentador"]),
        "conferencia": [],
        "render": {"estado": "parado", "saida": None},
    }


def faixa(tl, faixa_id):
    for f in tl["faixas"]:
        if f["id"] == faixa_id:
            return f
    raise KeyError(faixa_id)


def achar_clipe(tl, faixa_id, clipe_id):
    for c in faixa(tl, faixa_id)["clipes"]:
        if c["id"] == clipe_id:
            return c
    return None


CAMPOS_EDITAVEIS = {"inicio", "fim", "texto", "label", "tipo", "cor", "posicao", "midia", "ganho_db", "palavras"}


def atualizar_clipe(tl, faixa_id, clipe_id, mudancas):
    c = achar_clipe(tl, faixa_id, clipe_id)
    if c is None:
        raise KeyError(f"{faixa_id}/{clipe_id}")
    limpo = {k: v for k, v in (mudancas or {}).items() if k in CAMPOS_EDITAVEIS}
    novo = {**c, **limpo}
    dur = tl["projeto"]["duracao"] or 1e9
    ini = max(0.0, float(novo.get("inicio", 0)))
    fim = min(dur, float(novo.get("fim", ini)))
    if fim - ini < 0.05:
        raise ValueError("O bloco precisa ter pelo menos 0,05 s.")
    novo["inicio"], novo["fim"] = round(ini, 3), round(fim, 3)
    if faixa_id == "legendas" and "texto" in limpo and "palavras" not in limpo:
        novo["palavras"] = redistribuir_palavras(novo["texto"], novo["inicio"], novo["fim"])
    c.clear()
    c.update(novo)
    return c


def redistribuir_palavras(texto, ini, fim):
    """Word timings for an edited caption: spread by word length."""
    palavras = [p for p in str(texto).split() if p]
    if not palavras:
        return []
    pesos = [max(2, len(p)) for p in palavras]
    total = sum(pesos)
    out, t = [], ini
    for p, w in zip(palavras, pesos):
        d = (fim - ini) * w / total
        out.append({"p": p, "i": round(t, 3), "f": round(t + d, 3)})
        t += d
    return out


def remover_clipe(tl, faixa_id, clipe_id):
    f = faixa(tl, faixa_id)
    antes = len(f["clipes"])
    f["clipes"] = [c for c in f["clipes"] if c["id"] != clipe_id]
    return len(f["clipes"]) < antes


def proximo_id(tl, prefixo):
    usados = {c["id"] for f in tl["faixas"] for c in f["clipes"]}
    n = 1
    while f"{prefixo}{n}" in usados:
        n += 1
    return f"{prefixo}{n}"


def janelas_de_cena(tl):
    """[(ini, fim)] where a scene covers the screen (the presenter goes to PiP)."""
    return sorted((c["inicio"], c["fim"]) for c in faixa(tl, "cenas")["clipes"])
