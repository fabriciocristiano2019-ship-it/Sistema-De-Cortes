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


def test_tiroteio_entre_dois_assuntos_tambem_fica():
    secoes = [{"id": "s1", "fonte_i": 1.0, "fonte_f": 5.0}, {"id": "s2", "fonte_i": 9.0, "fonte_f": 12.0},
              {"id": "s3", "fonte_i": 14.0, "fonte_f": 20.0}, {"id": "s4", "fonte_i": 22.0, "fonte_f": 25.0}]
    assert s2_roteiro._emendar_assuntos(secoes, {"s1", "s2", "s3", "s4"}) == [(1.0, 25.0)]
    assert s2_roteiro._emendar_assuntos(secoes, {"s1", "s2", "s4"}) == [(1.0, 12.0), (22.0, 25.0)]


def test_preparar_do_comeco_ao_fim_com_um_video_de_verdade(tmp_path, monkeypatch):
    """Roda a função inteira (só o Whisper é de mentira): foi aqui que um nome repetido parou o sistema."""
    import numpy as np

    from backend import config, sintese, timeline, transcricao
    monkeypatch.setattr(config, "DATA", tmp_path / "data")
    som = 0.02 * np.random.default_rng(3).standard_normal(60 * 16000).astype(np.float32)
    som[20 * 16000:32 * 16000] *= 20                                    # 12 s de barulho forte
    sintese.salvar_wav(tmp_path / "s.wav", som, 16000)
    video = tmp_path / "live.mp4"
    cortes.ffmpeg.rodar(["-f", "lavfi", "-i", "color=navy:s=320x180:r=30:d=60", "-i", tmp_path / "s.wav", "-c:v", "libx264",
                         "-preset", "ultrafast", "-c:a", "aac", "-shortest", video])
    fala = [{"p": f"palavra{k}" + ("." if k % 6 == 5 else ""), "i": round(k * 0.4, 2), "f": round(k * 0.4 + 0.35, 2)} for k in range(145)]
    monkeypatch.setattr(transcricao, "modelo", lambda nome: None)
    monkeypatch.setattr(transcricao, "baixado", lambda nome: True)
    def ouvir(sinal, idioma, nome, ao_ouvir=None, checar=None, beam=5):
        if ao_ouvir:
            ao_ouvir(fala[:6], 2.4)
        return fala, "pt"
    monkeypatch.setattr(transcricao, "ouvir", ouvir)
    ouviram = []

    class Ctx:
        projeto = {**timeline.PROJETO_PADRAO, "entrada": str(video)}

        def caminho(self, *partes):
            p = tmp_path.joinpath("proj", *partes)
            p.parent.mkdir(parents=True, exist_ok=True)
            return p

        def url(self, p):
            return str(p)

        def ev(self, tipo, agente, **dados):
            if tipo == "palavras":
                ouviram.append(agente)

        def __getattr__(self, nome):
            return lambda *a, **k: None

    planos = cortes.preparar(Ctx(), 2, 15)
    assert ouviram and set(ouviram) == {"aida"}                          # quem ouve o vídeo longo é a A.I.D.A. (a bolinha certa se mexe)
    assert len(planos) == 2
    for plano in planos:
        assert plano["arquivo"] == str(video) and plano["trecho"][1] > plano["trecho"][0]
        palavras = timeline.ler_json(plano["transcricao"], {})["palavras"]
        assert palavras and 0 <= palavras[0]["i"] and palavras[-1]["f"] <= plano["fim"] - plano["ini"] + 0.05
    assert not list((tmp_path / "proj").rglob("corte_*.mp4"))            # nenhuma cópia pesada do vídeo
    sub = cortes.sub_projeto(Ctx.projeto, planos[0])
    assert sub["entrada"] == str(video) and sub["trecho"] == planos[0]["trecho"]
