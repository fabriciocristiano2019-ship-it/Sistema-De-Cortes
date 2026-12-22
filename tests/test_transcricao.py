"""Testes da transcrição: só as partes com ação, sem ouvir de novo, sem misturar partes do vídeo."""
import numpy as np
import pytest

from backend import config, cortes, sintese, transcricao


@pytest.fixture
def falso_whisper(monkeypatch, tmp_path):
    """Um "Whisper" de mentira: uma palavra por segundo, com o segundo do vídeo no nome (vem no próprio som)."""
    chamadas = []

    def ouvir(sinal, idioma, nome, ao_ouvir=None, checar=None, vocabulario=None, beam=5):
        chamadas.append(round(sinal.size / 16000))
        ws = [{"p": f"p{int(round(sinal[int((k + 0.5) * 16000)] * 1000))}", "i": k + 0.1, "f": k + 0.6} for k in range(sinal.size // 16000)]
        if ao_ouvir:
            ao_ouvir(ws, len(ws))
        return ws, "pt"

    monkeypatch.setattr(transcricao, "ouvir", ouvir)
    monkeypatch.setattr(config, "DATA", tmp_path / "data")
    return chamadas


def test_video_longo_ouve_so_as_partes_com_acao():
    mapa = [0.1] * 7200
    for a in (900, 2400, 4000):
        mapa[a:a + 90] = [0.9] * 90
    janelas = transcricao.janelas_para_ouvir(mapa, 3, 60, 7200)
    assert sum(b - a for a, b in janelas) < 7200 * 0.2
    for a in (900, 2400, 4000):
        assert any(x <= a and a + 90 <= y for x, y in janelas)
    assert all(b > a for a, b in janelas) and all(a2 > b1 for (_, b1), (a2, _) in zip(janelas, janelas[1:]))
    assert transcricao.janelas_para_ouvir(mapa, 30, 60, 7200) == [(0.0, 7200.0)]      # 30 cortes: precisa de quase tudo
    assert transcricao.janelas_para_ouvir(mapa[:500], 3, 60, 500) == [(0.0, 500.0)]   # vídeo curto: inteiro
    assert transcricao.janelas_para_ouvir([], 3, 60, 7200) == [(0.0, 7200.0)]


def test_nao_ouve_de_novo_o_mesmo_video_e_nao_confunde_com_outro(falso_whisper, tmp_path):
    som = np.repeat(np.arange(60) / 1000, 16000).astype(np.float32)
    wav = tmp_path / "som.wav"
    sintese.salvar_wav(wav, som, 16000)
    video = tmp_path / "video.mp4"
    video.write_bytes(b"live de ontem" * 9999)
    ouvido = []
    g = transcricao.Guardado(video, "small", "pt")
    ws, idioma, prontas = transcricao.ouvir_janelas(wav, [(10.0, 20.0), (40.0, 50.0)], "pt", "small", g, lambda n, ate: ouvido.append(ate))
    assert [w["p"] for w in ws] == [f"p{k}" for k in [*range(10, 20), *range(40, 50)]]
    assert abs(ws[0]["i"] - 10.1) < 0.01 and ouvido == [20, 50] and prontas == 0 and falso_whisper == [10, 10]
    # de novo, e um pedaço menor: já está guardado
    de_novo, _, prontas = transcricao.ouvir_janelas(wav, [(10.0, 20.0), (42.0, 48.0)], "pt", "small", transcricao.Guardado(video, "small", "pt"))
    assert prontas == 2 and falso_whisper == [10, 10] and [w["p"] for w in de_novo][-1] == "p47"
    # outro vídeo com o mesmo nome (todo envio vira input/video.mp4), ou outro modelo: ouve
    assert transcricao.Guardado(video, "medium", "pt").achar(10, 20) is None
    video.write_bytes(b"live de hoje!" * 9999)
    assert transcricao.Guardado(video, "small", "pt").achar(10, 20) is None


def test_transcricao_guardada_estragada_nao_trava(falso_whisper, tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x" * 100)
    g = transcricao.Guardado(video, "small", "pt")
    g.pasta.mkdir(parents=True)
    g.arq.write_text("{estragado", encoding="utf-8")
    assert transcricao.Guardado(video, "small", "pt").janelas == []


def test_um_corte_nunca_pula_de_uma_parte_ouvida_para_outra():
    palavras = []
    for base in (100, 3000):
        t = base
        while t < base + 40:
            for k in range(5):
                palavras.append({"p": "palavra" + ("." if k == 4 else ""), "i": round(t, 2), "f": round(t + 0.3, 2)})
                t += 0.35
            t += 0.3
    janelas = [(90.0, 150.0), (2990.0, 3050.0)]
    for e in cortes.escolher(palavras, 4, 20, 7200, janelas=janelas):
        assert e["fim"] - e["ini"] < 40
    assert len(cortes.escolher(palavras, 4, 20, 7200, janelas=janelas)) == 2


def test_memoria_livre_e_um_numero_que_faz_sentido():
    livre = transcricao.memoria_livre_gb()
    assert livre is None or 0 < livre < 4000


def test_releitura_so_acontece_quando_vale_a_pena(falso_whisper, monkeypatch, tmp_path):
    monkeypatch.setattr(transcricao, "modelo", lambda nome: object())
    monkeypatch.setattr(transcricao, "_reler", {"baixando": None, "lento": False})
    wav = tmp_path / "c.wav"
    sintese.salvar_wav(wav, np.full(16000 * 10, 0.007, dtype=np.float32), 16000)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"abc" * 5000)
    antes = [{"p": "oi", "i": 0.1, "f": 0.4}] * 10
    monkeypatch.setattr(transcricao, "memoria_livre_gb", lambda: 16.0)
    monkeypatch.setattr(transcricao, "baixado", lambda nome: False)
    assert transcricao.reler(wav, "pt", antes) is None                         # modelo ainda não chegou: não espera
    monkeypatch.setattr(transcricao, "baixado", lambda nome: True)
    monkeypatch.setattr(transcricao, "memoria_livre_gb", lambda: 2.0)
    transcricao.esvaziar()
    assert transcricao.reler(wav, "pt", antes) is None                         # sem memória
    monkeypatch.setattr(transcricao, "memoria_livre_gb", lambda: 16.0)
    assert len(transcricao.reler(wav, "pt", antes, video, (30.0, 40.0))) == 10
    vezes = len(falso_whisper)
    assert len(transcricao.reler(wav, "pt", antes, video, (30.0, 40.0))) == 10 and len(falso_whisper) == vezes   # guardado
    assert transcricao.reler(wav, "pt", antes * 3) is None                     # ouviu bem menos: fica com a primeira
    monkeypatch.setattr(transcricao, "_reler", {"baixando": None, "lento": True})
    assert transcricao.reler(wav, "pt", antes) is None                         # PC lento: pula nos próximos
