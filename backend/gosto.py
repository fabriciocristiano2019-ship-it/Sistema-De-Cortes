"""O gosto do dono: os cortes que ele aprova na Biblioteca mudam a escolha dos próximos.

Cada corte pronto guarda, em ``output/.motivos.json``, por que foi escolhido (ação, reação, começo, final…).
``aprender`` compara os aprovados e publicados com os que ficaram para trás NA MESMA RODADA: se os aprovados
têm mais reação do que os outros, a reação passa a pesar mais. É de propósito um empurrão, e não uma virada:

* só começa com ``MINIMO`` aprovados que tenham com quem ser comparados;
* cada peso muda no máximo 40%, e menos que isso com poucos exemplos;
* rodada em que nada foi aprovado não conta: o dono pode só não ter olhado ainda.
"""
import math

from . import biblioteca, config, timeline

MINIMO = 3
LIMITE = 0.4
# só o que descreve o corte. Vício de fala, buraco e duração são defeito para qualquer gosto.
CAMPOS = {"reacao": "reação na voz", "palavras_reacao": "espanto e risada na fala", "acao": "ação no som", "palavras_acao": "ação na fala",
          "abertura": "começo já no momento forte", "gancho": "pergunta no começo", "fecho": "final com desfecho",
          "densidade": "fala corrida"}


def _arquivo():
    return config.OUTPUT / ".motivos.json"


def _ler():
    dados = timeline.ler_json(_arquivo(), {})
    return dados if isinstance(dados, dict) else {}


def registrar(video, motivos):
    """Guarda por que o corte foi escolhido. Vídeo inteiro (sem escolha) não entra. Nunca atrapalha a entrega."""
    if not motivos:
        return
    try:
        dados = _ler()
        dados[video.resolve().relative_to(config.OUTPUT.resolve()).as_posix()] = {k: motivos[k] for k in CAMPOS if k in motivos}
        timeline.salvar_json(_arquivo(), dados)
    except (OSError, ValueError):
        pass


def _numeros(m):
    return isinstance(m, dict) and all(isinstance(v, (int, float)) and math.isfinite(v) for v in m.values())


def aprender():
    """({pista: multiplicador do peso}, frase para o terminal). Sem exemplos bastantes: ({}, None)."""
    try:
        situacoes, rodadas = biblioteca.ler_situacoes(), {}
        for chave, m in _ler().items():
            if _numeros(m):
                bom = (situacoes.get(chave) or {}).get("situacao") in ("aprovado", "publicado")
                rodadas.setdefault(chave.split("/")[0], ([], []))[0 if bom else 1].append(m)
    except (AttributeError, TypeError):
        return {}, None                                       # arquivo mexido à mão: fica com os pesos de fábrica
    # cada aprovado contra a média dos que ficaram para trás na mesma rodada
    difs = [{c: b.get(c, 0.0) - sum(r.get(c, 0.0) for r in resto) / len(resto) for c in CAMPOS}
            for bons, resto in rodadas.values() if resto for b in bons]
    n = len(difs)
    if n < MINIMO:
        return {}, None
    pesos = {}
    for c in CAMPOS:
        vs = [d[c] for d in difs]
        media = sum(vs) / n
        desvio = math.sqrt(sum((v - media) ** 2 for v in vs) / n) + 0.1
        forca = math.tanh(media / desvio) * n / (n + 6)       # diferença que se repete vale; poucos exemplos, pouco efeito
        if abs(forca) >= 0.1:
            pesos[c] = round(1 + LIMITE * forca, 3)
    if not pesos:
        return {}, None
    mais = [CAMPOS[c] for c in sorted(pesos, key=lambda c: -pesos[c]) if pesos[c] > 1][:2]
    menos = [CAMPOS[c] for c in sorted(pesos, key=lambda c: pesos[c]) if pesos[c] < 1][:1]
    partes = ([f"mais {' e '.join(mais)}"] if mais else []) + ([f"menos {menos[0]}"] if menos else [])
    return pesos, f"Aprendi com {n} vídeo(s) aprovado(s) na Biblioteca: {'; '.join(partes)}."
