"""Testes da sonoplastia: onde cada efeito cai, em que volume, e o volume final do corte."""
import copy
import math
import re
import subprocess
import wave

import numpy as np
import pytest

from backend import ffmpeg, sintese, sonoplastia, timeline

SR = sonoplastia.SR


@pytest.fixture(autouse=True)
def sons_numa_pasta_de_teste(tmp_path, monkeypatch):
    monkeypatch.setattr(sonoplastia, "pasta_dos_sons", lambda: tmp_path / "sons")


def _jogo(dur, pancadas, seed=3):
    """Som de jogo: ruído contínuo, rajadas de tiro e uma explosão em cada instante de ``pancadas``."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(dur * SR)) / SR
    x = 0.05 * rng.standard_normal(t.size).astype(np.float32)
    for k in range(int(dur * 4)):
        i = int(k / 4 * SR)
        n = int(0.05 * SR)
        x[i:i + n] += (0.12 * rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 60)).astype(np.float32)[: x.size - i]
    for p in pancadas:
        i = int(p * SR)
        n = min(int(0.9 * SR), x.size - i)
        tt = np.arange(n) / SR
        x[i:i + n] += ((0.5 * np.sin(2 * math.pi * 55 * tt) + 0.35 * rng.standard_normal(n)) * np.exp(-tt * 5)).astype(np.float32)
    return x


def _timeline(dur, zooms=(), palavras=(), forca="fortes"):
    tl = timeline.novo_timeline(copy.deepcopy(timeline.PROJETO_PADRAO), {"caminho": "x", "tem_audio": True})
    tl["projeto"]["duracao"] = dur
    tl["cortes"] = [[0.0, dur]]
    tl["audio"]["efeitos_forca"] = forca
    timeline.faixa(tl, "apresentador")["clipes"] = [{"id": "a1", "inicio": 0.0, "fim": dur, "fonte_in": 0.0}]
    timeline.faixa(tl, "destaques")["clipes"] = [
        {"id": f"x{k}", "tipo": "zoom", "inicio": a, "fim": a + 1.5, "escala": 1.1} for k, a in enumerate(zooms)]
    timeline.faixa(tl, "legendas")["clipes"] = [
        {"id": f"l{k}", "inicio": a, "fim": b, "texto": p, "palavras": [{"p": p, "i": a, "f": b}]}
        for k, (p, a, b) in enumerate(palavras)]
    return tl


def _planejar(tl, x):
    clipes = sonoplastia.planejar(tl, x[::3], SR // 3, tl["audio"]["efeitos_forca"])
    for k, c in enumerate(clipes, 1):
        c["id"] = f"e{k}"
    timeline.faixa(tl, "audio")["clipes"] = clipes
    return clipes


def _auge(c):
    return c["inicio"] + sonoplastia.som(c["som"])[1]


def _montar(tl, x, destino):
    medidas = sonoplastia.montar(tl, np.stack([x, x], axis=1).copy(), None, destino)
    with wave.open(str(destino)) as w:
        assert (w.getframerate(), w.getnchannels()) == (SR, 2)
        y = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2).astype(np.float32) / 32768
    return y, medidas


def test_corte_de_60s_tem_de_12_a_20_efeitos_bem_espacados():
    x = _jogo(60, [14.0, 31.0, 47.5])
    tl = _timeline(60.0, zooms=[5, 9, 20, 26, 38, 43, 54], palavras=[("dinheiro", 23.0, 23.4), ("nunca", 35.0, 35.3)])
    clipes = _planejar(tl, x)
    assert 12 <= len(clipes) <= 20
    batidas = sorted(_auge(c) for c in clipes if not c["som"].startswith("subida"))
    assert min(b - a for a, b in zip(batidas, batidas[1:])) >= 2.1
    assert batidas[0] < 0.05 and clipes[0]["som"].startswith("impacto")       # abre com impacto
    assert all(c["fim"] <= 60 for c in clipes)


def test_o_auge_do_som_cai_no_quadro_da_imagem():
    x = _jogo(40, [14.0, 31.0])
    clipes = _planejar(_timeline(40.0, zooms=[6.0, 21.0]), x)
    um_quadro = 1 / 30
    impactos = [_auge(c) for c in clipes if "auge da ação" in c["label"]]
    assert impactos and all(min(abs(t - p) for p in (14.0, 31.0)) <= um_quadro for t in impactos)
    passadas = [_auge(c) for c in clipes if c["label"].endswith("· zoom")]
    assert passadas and all(min(abs(t - p) for p in (6.0, 21.0)) <= um_quadro for t in passadas)
    # a subida termina junto com o impacto
    for c in clipes:
        if c["som"].startswith("subida"):
            assert min(abs(c["fim"] - t) for t in impactos) <= um_quadro


def test_o_auge_medido_e_mesmo_o_ponto_mais_forte_do_som():
    for nome in sonoplastia.SONS:
        x, auge, volume = sonoplastia.som(nome)
        energia = np.convolve((x ** 2).mean(axis=1), np.ones(240) / 240, mode="same")
        assert abs(int(energia.argmax()) / SR - auge) < 0.02, nome
        assert np.abs(x).max() <= 0.91 and volume > -13, nome                 # encorpado: aparece no celular


def test_cada_efeito_fica_acima_do_jogo_e_o_volume_final_e_menos_14(tmp_path):
    x = _jogo(30, [10.0, 22.0])
    tl = _timeline(30.0, zooms=[4, 15, 19, 26])
    clipes = _planejar(tl, x)
    com, medidas = _montar(tl, x, tmp_path / "com.wav")
    assert medidas["efeitos"] == len(clipes)
    assert abs(sonoplastia.lufs(com) + 14) < 0.5
    assert np.abs(com).max() <= 10 ** (-1.4 / 20)                              # não estoura
    # o jogo como ele toca naquela hora, já com o recuo, contra o efeito
    cama = np.stack([x, x], axis=1).copy()
    sonoplastia._nivelar(cama)
    lista = sonoplastia.ganhos(tl, cama, SR)
    sonoplastia._multiplicar(cama, sonoplastia.recuo_do_jogo(tl, lista, 30.0), sonoplastia.CONTROLE)
    for c, t, ganho, _ in lista:
        if c["som"].startswith("subida"):
            continue
        efeito = sonoplastia.som(c["som"])[2] + ganho
        jogo = max(sonoplastia.nivel(cama, SR, u, u + 0.1) for u in (max(0, t - 0.05), t))
        assert efeito - jogo >= 3.0, c["label"]


def test_as_forcas_mudam_quantidade_e_volume(tmp_path):
    x = _jogo(60, [14.0, 31.0, 47.5])
    zooms = [5, 9, 20, 26, 38, 43, 54]
    n, volume = {}, {}
    for forca in ("fortes", "medios", "leves", "desligado"):
        tl = _timeline(60.0, zooms=zooms, forca=forca)
        n[forca] = len(_planejar(tl, x))
        lista = sonoplastia.ganhos(tl, np.stack([x, x], axis=1), SR)
        volume[forca] = np.mean([sonoplastia.som(c["som"])[2] + g for c, _, g, _ in lista]) if lista else None
    assert n["fortes"] > n["medios"] > n["leves"] > 0 == n["desligado"]
    assert volume["fortes"] > volume["medios"] > volume["leves"]


def test_desligar_vale_mesmo_com_os_blocos_na_linha_do_tempo(tmp_path):
    x = _jogo(12, [6.0])
    tl = _timeline(12.0, zooms=[3, 8])
    assert _planejar(tl, x)
    tl["audio"]["efeitos_forca"] = "desligado"
    assert _montar(tl, x, tmp_path / "sem.wav")[1]["efeitos"] == 0


def test_projeto_antigo_sem_as_chaves_novas_continua_abrindo(tmp_path):
    x = _jogo(8, [])
    tl = _timeline(8.0)
    tl["audio"] = {"voz_db": 0.0, "musica_db": -16.0, "ducking": True, "loudnorm": True, "alvo_lufs": -14.0, "efeitos_db": -8.0}
    timeline.faixa(tl, "audio")["clipes"] = [{"id": "m1", "tipo": "musica", "inicio": 0, "fim": 8.0}]
    y, medidas = _montar(tl, x, tmp_path / "a.wav")
    assert medidas["efeitos"] == 0 and abs(sonoplastia.lufs(y) + 14) < 0.5


def test_lufs_igual_ao_do_ffmpeg(tmp_path):
    arq = tmp_path / "s.wav"
    x = np.stack([_jogo(12, [4.0, 9.0], 1), _jogo(12, [4.0, 9.0], 2)], axis=1) * 0.4
    sintese.salvar_wav(arq, x)
    r = subprocess.run([ffmpeg.binario(), "-hide_banner", "-i", str(arq), "-af", "ebur128", "-f", "null", "-"], capture_output=True)
    txt = r.stderr.decode("utf-8", "replace")
    do_ffmpeg = float(re.search(r"I:\s+(-?[\d.]+) LUFS", txt[txt.rfind("Summary"):]).group(1))
    assert abs(sonoplastia.lufs(x) - do_ffmpeg) < 0.3


def test_emendar_corta_no_quadro_exato_e_aguenta_som_curto():
    bruto = np.full((SR * 4, 2), 1000, dtype="<i2")
    cama = sonoplastia.emendar(bruto, [(0.5, 1.5), (2.0, 5.0)])                # o som acaba em 4 s, a imagem em 5 s
    assert len(cama) == 4 * SR
    assert abs(cama[SR // 2, 0] - 1000 / 32768) < 1e-6
    assert abs(cama[SR, 0]) < 1e-4                                             # sem estalo na emenda
    assert np.all(cama[int(3.1 * SR):] == 0)


def test_a_trilha_abaixa_quando_tem_voz():
    x = np.zeros((SR * 6, 2), dtype=np.float32)
    x[2 * SR:4 * SR] = 0.2
    curva = sonoplastia._curva_da_trilha(x, -16, True, 6.0)
    livre, falando = curva[int(1.5 * 100)], curva[int(3.5 * 100)]
    assert 20 * math.log10(livre / falando) > 10


def test_corte_de_silencio_nao_quebra(tmp_path):
    x = np.zeros(SR * 5, dtype=np.float32)
    tl = _timeline(5.0)
    _planejar(tl, x)
    y, _ = _montar(tl, x, tmp_path / "z.wav")
    assert np.isfinite(y).all() and np.abs(y).max() <= 1.0


def test_os_sons_ficam_guardados_e_nao_sao_refeitos():
    a = sonoplastia.arquivo("impacto-1")
    quando = a.stat().st_mtime_ns
    assert sonoplastia.arquivo("impacto-1").stat().st_mtime_ns == quando
    assert not list(a.parent.glob("*.parcial"))


def test_trocar_a_forca_na_tela_substitui_os_efeitos_em_vez_de_somar(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from backend import config, server
    from backend.sessao import SESSAO
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(config, "PROJETO_PADRAO", tmp_path / "project.json")
    x = _jogo(30, [10.0, 22.0])
    tl = _timeline(30.0, zooms=[4, 15, 19, 26])
    pasta = tmp_path / "live"
    pasta.mkdir()
    sintese.salvar_wav(pasta / "audio16k.wav", x[::3], SR // 3)
    antes = (SESSAO.projeto, SESSAO.pasta, SESSAO.tl, SESSAO.ctx, SESSAO.sub, SESSAO.estado)
    try:
        SESSAO.abrir({**copy.deepcopy(timeline.PROJETO_PADRAO), "nome": "live"})
        SESSAO.ctx, SESSAO.sub, SESSAO.tl = None, None, tl
        web = TestClient(server.criar_app(), base_url="http://localhost:3010")
        conta = {}
        for forca in ("fortes", "leves", "desligado", "fortes"):
            assert web.patch("/api/projeto", json={"audio": {"efeitos_forca": forca}}).status_code == 200
            agora = [c for c in timeline.faixa(tl, "audio")["clipes"] if c["tipo"] == "efeito"]
            assert conta.setdefault(forca, len(agora)) == len(agora)
            assert len({c["id"] for c in agora}) == len(agora)
        assert conta["fortes"] > conta["leves"] > 0 == conta["desligado"]
        assert web.patch("/api/projeto", json={"audio": {"efeitos_forca": "altíssimos"}}).status_code == 400
    finally:
        SESSAO.projeto, SESSAO.pasta, SESSAO.tl, SESSAO.ctx, SESSAO.sub, SESSAO.estado = antes
