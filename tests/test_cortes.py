"""Testes dos cortes do vídeo longo: tiroteio sem fala fica, silêncio sai, e 60 s continua 60 s."""
import random

import pytest

from backend import cortes
from backend.pipeline import s2_roteiro

P = {"silencio_min": 0.35, "respiro": 0.10, "cortar_silencios": True}


def _fala(ini, texto, passo=0.3):
    ws, t = [], ini
    for p in texto.split():
        ws.append({"p": p, "i": round(t, 2), "f": round(t + passo - 0.05, 2)})
        t += passo
    return ws


def test_tiroteio_sem_fala_fica_e_silencio_sai():
    palavras = _fala(1, "Olha ele ali agora.") + _fala(6, "Morreu, matei os dois!") + _fala(12, "Que calma.")
    mapa = [0.1] * 2 + [0.9] * 4 + [0.8] * 1 + [0.1] * 12              # ação de 2 a 7 s; depois calmo
    ficam = cortes.pausas_com_acao(palavras, mapa)
    assert len(ficam) == 1 and 2.0 <= ficam[0][0] < 2.7 and 3.3 <= ficam[0][1] - ficam[0][0] <= 4.0
    regioes = s2_roteiro._regioes(palavras, [], [(0, 14)], P, 14, ficam)
    dentro = lambda t: any(a <= t <= b for a, b in regioes)              # noqa: E731
    assert all(dentro(t) for t in (2.5, 3.5, 4.5, 5.5)) and not dentro(9.5)
    assert not cortes.pausas_com_acao(palavras, [0.1] * 14) and not cortes.pausas_com_acao(palavras, [])


def test_pausa_comprida_guarda_so_os_4_segundos_com_mais_acao():
    palavras = _fala(0, "Atira nele!") + _fala(20, "Acabou.")
    mapa = [0.65] * 12 + [0.95] * 4 + [0.65] * 6                         # o auge é de 12 a 16 s
    (a, b), = cortes.pausas_com_acao(palavras, mapa)
    assert abs((b - a) - cortes.PAUSA_ACAO) < 0.01 and abs(a - 12) <= 0.6


def test_o_pedaco_do_mapa_do_corte_da_o_mesmo_resultado_do_video_inteiro():
    rnd = random.Random(3)
    mapa = [rnd.choice([0.2, 0.7, 0.9]) for _ in range(120)]
    palavras = [w for k in range(12) for w in _fala(5 + k * 9.3, "Uma frase qualquer aqui agora.")]
    inteiro = cortes.pausas_com_acao(palavras, mapa)
    ini, fim = 31.37, 90.0
    trecho = [{**w, "i": round(w["i"] - ini, 3), "f": round(w["f"] - ini, 3)} for w in palavras if ini <= w["i"] and w["f"] <= fim]
    pedaco = cortes.pausas_com_acao(trecho, mapa[int(ini):int(fim) + 2], inicio=int(ini) - ini)
    esperado = [(a - ini, b - ini) for a, b in inteiro if a >= trecho[0]["i"] + ini and b <= trecho[-1]["f"] + ini]
    assert len(pedaco) == len(esperado) > 3
    assert all(abs(x - y) < 0.02 for p, e in zip(pedaco, esperado) for x, y in zip(p, e))


@pytest.mark.parametrize("semente", range(6))
@pytest.mark.parametrize("alvo", [30, 60])
def test_a_conta_da_escolha_e_a_mesma_da_tesoura_com_acao(semente, alvo):
    """Live com pausas e tiroteio espalhado: o corte pedido com 60 s sai com 60 s."""
    rnd = random.Random(semente)
    palavras, t = [], 0.0
    while t < 1500:
        n = rnd.randint(4, 12)
        for j in range(n):
            palavras.append({"p": f"palavra{j}" + ("." if j == n - 1 else ""), "i": round(t, 2), "f": round(t + 0.28, 2)})
            t += 0.28 + rnd.choice([0.05, 0.1, 0.2, 0.6])
        t += rnd.uniform(0.8, 6.0)
    mapa, nivel = [], 0.2
    for k in range(int(t) + 1):
        if k % 15 == 0:
            nivel = rnd.choice([0.15, 0.3, 0.75, 0.9])
        mapa.append(nivel)
    escolhidos = cortes.escolher(palavras, 5, alvo, t, acao=mapa)
    assert len(escolhidos) == 5
    ficam = cortes.pausas_com_acao(palavras, mapa)
    for e in escolhidos:
        manter = [(e["ini"], e["fim"])]
        final = sum(b - a for a, b in s2_roteiro._regioes(palavras, [], manter, P, t, ficam))
        assert alvo * 0.92 <= final <= alvo * 1.27, (final, e)


def test_o_corte_leva_o_pedaco_certo_do_mapa():
    plano = {"n": 2, "arquivo": "x.mp4", "transcricao": "x.json", "acao": [0.5, 0.9], "acao_inicio": -0.25}
    sub = cortes.sub_projeto({"nome": "live", "entrada": "y.mp4"}, plano)
    assert sub["acao"] == {"mapa": [0.5, 0.9], "inicio": -0.25} and sub["n_corte"] == 2
