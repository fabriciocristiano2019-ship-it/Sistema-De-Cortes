"""O olhar de editor profissional de shorts.

As regras que um editor de vídeos curtos (TikTok, Reels, Shorts) segue, num lugar só,
para as etapas usarem:

1. **Gancho nos 3 primeiros segundos.** Nada de "e aí pessoal, tudo bem?": a saudação
   do começo sai e o vídeo abre direto na primeira frase com conteúdo.
2. **Sem vícios de fala.** "Hum", "ahn", "éé" e pausas viram corte seco (jump cut).
3. **Ritmo visual.** A imagem muda a cada 2 a 4 segundos: zoom alternado em cada corte
   seco (esconde o pulo da imagem), zoom quando entra assunto novo, cenas de apoio,
   selos. Trecho longo sem nada mudando ganha um zoom leve.
4. **Legenda curta e grande.** Poucas palavras por vez, em maiúsculas, a palavra
   falada acesa, fora das bordas onde ficam os botões das redes.
5. **Duração de short.** Ideal até 60 s; até 90 s ainda funciona.
6. **Final que fecha.** O vídeo termina numa frase completa, não no meio de uma ideia.
7. **Áudio limpo.** Voz na frente, trilha baixa que abaixa na fala, -14 LUFS.

Cada regra é uma função pequena e testável; a conferência mostra o resultado de cada uma.
"""
import re

from . import texto

# interjeições e enrolação que um editor tira (comparadas já normalizadas, sem acento)
VICIOS = {"hum", "hm", "hmm", "humm", "ham", "ahn", "ah", "ahh", "aham", "eh", "ehh", "ee", "eee", "eeee",
          "uh", "uhm", "hã", "ha", "han", "ã", "ãh", "aa", "aaa"}
# começos que esfriam o gancho: saudação e "deixa eu te falar"
SAUDACOES = ("e ai", "e aí", "fala galera", "fala pessoal", "fala ai", "ola", "olá", "oi ", "oi,", "bom dia",
             "boa tarde", "boa noite", "tudo bem", "tudo bom", "salve", "pessoal,", "galera,", "seja bem vindo",
             "sejam bem vindos", "bem vindos", "bem-vindos", "deixa eu", "antes de comecar", "antes de começar",
             "nesse video", "neste video", "no video de hoje", "hoje eu vou")

SILENCIO_MAX = 0.35        # pausa maior que isto é cortada (ritmo de short)
RESPIRO = 0.10             # folga em volta de cada fala, para a palavra não sair cortada
RITMO_MAX = 4.5            # segundos sem nenhuma mudança na imagem antes de ganhar um zoom leve
DURACAO_IDEAL = 60.0
DURACAO_MAXIMA = 90.0


def _norm(p):
    return texto.normalizar(texto.limpar_palavra(p))


def e_vicio(palavra):
    """True para uma interjeição / enrolação ("hum", "ahn", "éééé")."""
    n = _norm(palavra)
    return bool(n) and (n in VICIOS or bool(re.fullmatch(r"(e|a|u|h|m)\1{2,}h?", n)))


def tirar_vicios(palavras):
    """Devolve (palavras sem os vícios, lista dos vícios tirados)."""
    limpas, tirados = [], []
    for w in palavras:
        (tirados if e_vicio(w["p"]) else limpas).append(w)
    return limpas, tirados


def _palavras_norm(t):
    return re.findall(r"\w+", texto.normalizar(t))


_SAUDACOES_N = [" ".join(_palavras_norm(s)) for s in SAUDACOES]


def e_saudacao(frase):
    """True quando a frase começa com saudação ("E aí pessoal", "Olá", "Bom dia"...)."""
    t = " ".join(_palavras_norm(frase))
    return any(t == s or t.startswith(s + " ") for s in _SAUDACOES_N)


def frases_do_gancho(frases, duracao_total, minimo_restante=8.0):
    """Quantas frases do começo são só saudação e podem sair sem perder o vídeo."""
    n = 0
    for f in frases[:3]:
        if not e_saudacao(f["texto"]):
            break
        n += 1
    if n and frases[n:] and frases[-1]["f"] - frases[n]["i"] >= min(minimo_restante, duracao_total * 0.5):
        return n
    return 0


def zooms_de_ritmo(clipes_apresentador, cenas, ocupados, dur):
    """Zoom alternado em cada corte seco + zoom leve onde a imagem fica parada demais.

    ``ocupados`` são janelas (ini, fim) que já têm zoom ou cena. Devolve clipes de zoom.
    """
    def livre(a, b):
        return all(b <= x or a >= y for x, y in ocupados + cenas)

    zooms = []
    for k, c in enumerate(clipes_apresentador[1:], 1):
        a, b = c["inicio"], c["fim"]
        if k % 2 == 1 and b - a >= 0.6 and livre(a, b):
            zooms.append({"tipo": "zoom", "inicio": round(a, 3), "fim": round(b, 3), "escala": 1.08,
                          "label": "Zoom no corte seco"})
    # trechos longos sem mudança: um zoom leve no meio
    mudancas = sorted({0.0, dur} | {c["inicio"] for c in clipes_apresentador}
                      | {x for a, b in cenas + ocupados for x in (a, b)}
                      | {z["inicio"] for z in zooms} | {z["fim"] for z in zooms})
    for a, b in zip(mudancas, mudancas[1:]):
        if b - a > RITMO_MAX:
            meio = a + (b - a) / 2 - 1.1
            if livre(meio, meio + 2.2):
                zooms.append({"tipo": "zoom", "inicio": round(meio, 3), "fim": round(min(dur, meio + 2.2), 3),
                              "escala": 1.06, "label": "Zoom de ritmo"})
    return zooms


def maior_trecho_parado(tl):
    """Maior intervalo (s) sem nenhuma mudança na imagem: corte, cena, zoom, selo, carimbo ou flash."""
    from . import timeline
    dur = tl["projeto"]["duracao"]
    marcas = {0.0, dur}
    for f in ("apresentador", "cenas", "destaques"):
        for c in timeline.faixa(tl, f)["clipes"]:
            marcas.update({c["inicio"], c["fim"]})
    m = sorted(x for x in marcas if 0 <= x <= dur)
    return max((b - a for a, b in zip(m, m[1:])), default=dur)


def regras_da_conferencia(tl):
    """As checagens de editor profissional que entram na conferência antes do render."""
    from . import timeline
    dur = tl["projeto"]["duracao"]
    leg = timeline.faixa(tl, "legendas")["clipes"]
    palavras = [w for c in leg for w in c.get("palavras", [])]
    primeira = palavras[0]["i"] if palavras else 0.0
    gancho = tl["roteiro"].get("gancho", "")
    parado = maior_trecho_parado(tl)
    # a última palavra falada que ficou no vídeo, com a pontuação da transcrição
    cortes = tl.get("cortes") or []
    fim_bruto = cortes[-1][1] if cortes else float("inf")
    faladas = [w for w in tl["transcricao"]["palavras"] if w["i"] < fim_bruto and not e_vicio(w["p"])]
    ultima = faladas[-1]["p"] if faladas else ""
    fecha = bool(re.search(r"[.!?…]$", ultima.strip())) or not faladas
    return [
        {"id": "gancho_rapido", "label": "Gancho nos 3 primeiros segundos (fala começa logo)",
         "ok": primeira <= 0.6 and not e_saudacao(gancho),
         "detalhe": f"primeira palavra em {primeira:.1f} s" + (" · começa com saudação" if e_saudacao(gancho) else "")},
        {"id": "ritmo", "label": f"Ritmo: a imagem muda pelo menos a cada {RITMO_MAX:.1f} s",
         "ok": parado <= RITMO_MAX + 0.3, "detalhe": f"maior trecho parado: {parado:.1f} s"},
        {"id": "duracao_short", "label": f"Duração de short (ideal até {DURACAO_IDEAL:.0f} s)",
         "ok": dur <= DURACAO_MAXIMA,
         "detalhe": f"{dur:.1f} s" + ("" if dur <= DURACAO_IDEAL else " · acima do ideal, ainda funciona" if dur <= DURACAO_MAXIMA
                                       else " · longo demais para short")},
        {"id": "final", "label": "Final numa frase completa", "ok": fecha,
         "detalhe": "termina com a frase fechada" if fecha else f"termina em “{ultima}”"},
    ]
