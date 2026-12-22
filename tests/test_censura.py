"""Testes do bip nos palavrões e do gancho na tela dos cortes de live."""
import copy

import numpy as np
import pytest

from backend import censura, estilos, graficos, postagem, sonoplastia, timeline
from backend.pipeline import s5_legendas, s6_montagem, s7_render

SR = sonoplastia.SR
NORMAIS = ("rola", "rolando", "curtir", "disputa", "disputar", "computador", "reputação", "porrada", "cuidado", "custa",
           "piranha", "corno", "focado", "deputado", "caramba", "cacetada", "putz", "merenda", "bosque", "pica-pau", "fogo",
           "vagabundo", "viada", "acumular", "documento", "chita", "fonte")


@pytest.mark.parametrize("padrao", censura.FALADOS)
def test_toda_palavra_da_lista_ganha_bip_e_asteriscos(padrao):
    palavra = padrao.rstrip("*") + ("o" if padrao.endswith("*") else "")
    for escrita in (palavra, palavra.upper() + "!", palavra.capitalize() + ","):
        assert censura.falado(escrita)
        m = censura.mascarar(escrita)
        assert m.startswith(escrita[0] + "***") and palavra.lower() not in m.lower()
        assert not censura.falado(m)


@pytest.mark.parametrize("palavra", NORMAIS)
def test_palavra_comum_nao_ganha_bip(palavra):
    assert not censura.falado(palavra) and censura.mascarar(palavra) == palavra


def test_todo_palavrao_da_voz_tambem_e_barrado_no_titulo():
    fora = [p for p in censura.FALADOS if not censura.tem_palavrao(p.rstrip("*") + ("o" if p.endswith("*") else ""))]
    assert not fora


def test_bip_cobre_a_palavra_e_respeita_as_vizinhas():
    ws = [{"p": "Que", "i": 1.0, "f": 1.2}, {"p": "porra", "i": 1.22, "f": 1.6}, {"p": "é", "i": 1.62, "f": 1.7},
          {"p": "essa?", "i": 1.72, "f": 2.0}, {"p": "Merda!", "i": 5.0, "f": 5.4}]
    b = censura.bips(ws, 5.45)
    assert len(b) == 2
    assert b[0][0] <= 1.22 - 0.05 and b[0][1] >= 1.6 + 0.05 and b[0][0] > 1.1 and b[0][1] < 1.72
    assert b[1][0] <= 4.9 and b[1][1] == 5.45                                   # não passa do fim do vídeo
    assert censura.bips([{"p": "puta", "i": 1, "f": 1.3}, {"p": "merda", "i": 1.35, "f": 1.7}])[0][1] >= 1.76   # colados: um só


def test_o_som_original_some_debaixo_do_bip(tmp_path):
    n = 4 * SR
    voz = 0.3 * np.sin(2 * np.pi * 220 * np.arange(n) / SR).astype(np.float32)
    cama = np.stack([voz, voz], axis=1).copy()
    sonoplastia._apitar(cama, [[1.0, 1.5]], -20.0)
    meio = cama[int(1.05 * SR):int(1.45 * SR), 0]
    f = np.abs(np.fft.rfft(meio * np.hanning(meio.size)))
    hz = np.fft.rfftfreq(meio.size, 1 / SR)
    assert f[(hz > 200) & (hz < 240)].max() < f[(hz > 980) & (hz < 1020)].max() * 0.01     # 220 Hz sumiu, 1 kHz ficou
    assert np.allclose(cama[: int(0.99 * SR), 0], voz[: int(0.99 * SR)])                   # fora dele, nada muda


class _Ctx:
    """O mínimo que as etapas usam para rodar fora do programa."""
    def __init__(self, tl, pasta, projeto=None):
        self.tl, self.pasta, self.projeto, self.logs = tl, pasta, projeto or {}, []

    def clipe(self, agente, faixa, clipe, de=None):
        timeline.faixa(self.tl, faixa)["clipes"].append(clipe)

    def log(self, texto, nivel="info", agente=None):
        self.logs.append(texto)

    def __getattr__(self, nome):
        return lambda *a, **k: None


def _live(fala, dur=20.0):
    tl = timeline.novo_timeline(copy.deepcopy(timeline.PROJETO_PADRAO), {"caminho": "x", "tem_audio": True, "duracao": dur})
    ws, t = [], 0.3
    for p in fala.split():
        ws.append({"p": p, "i": round(t, 2), "f": round(t + 0.3, 2)})
        t += 0.35
    tl["transcricao"]["palavras"] = ws
    tl["cortes"], tl["projeto"]["duracao"] = [[0.0, dur]], dur
    timeline.faixa(tl, "apresentador")["clipes"] = [{"id": "a1", "inicio": 0.0, "fim": dur, "fonte_in": 0.0}]
    tl["roteiro"].update({"titulo": ["Olha isso"], "secoes": [{"id": "s1", "titulo": "Gancho", "inicio": 0, "fim": dur}]})
    tl["apresentador"].update({"layout": "live", "rosto": [0.8, 0.7, 0.05, 0.1],
                               "live": {"cam_altura": 0.31, "cam": [0.68, 0.65, 0.29, 0.29], "tela": [0.2, 0, 0.46, 1]}})
    return tl


def test_legenda_sai_mascarada_e_o_bip_fica_guardado(tmp_path):
    tl = _live("Que porra é essa? Olha a polícia vindo aí caralho!")
    s5_legendas.executar(_Ctx(tl, tmp_path))
    texto = " ".join(c["texto"] for c in timeline.faixa(tl, "legendas")["clipes"])
    assert "p***" in texto and "c***" in texto and not censura.falado(texto)
    assert len(tl["audio"]["bips"]) == 2
    tl2 = _live("Que porra é essa?")
    tl2["audio"]["censura"] = False                                             # desligado em Configurações
    s5_legendas.executar(_Ctx(tl2, tmp_path))
    assert tl2["audio"]["bips"] == [] and "porra" in timeline.faixa(tl2, "legendas")["clipes"][0]["texto"]


def test_gancho_so_no_comeco_sem_tocar_na_webcam_nem_na_legenda(tmp_path):
    tl = _live("Olha a viatura vindo! Foge da polícia, fuga fuga!")
    s5_legendas.executar(_Ctx(tl, tmp_path))
    s6_montagem.executar(_Ctx(tl, tmp_path, {"jogo": "GTA 6"}))
    ganchos = [f for f in timeline.faixa(tl, "destaques")["clipes"] if f["tipo"] == "gancho"]
    assert len(ganchos) == 1 and ganchos[0]["inicio"] == 0 and 2 <= ganchos[0]["fim"] <= 3
    # o mesmo gancho do título para postar
    assert " ".join(ganchos[0]["texto"].split()) in tl["postagem"]["titulo"]
    assert not censura.tem_palavrao(ganchos[0]["texto"])
    g = np.array(graficos.titulo(ganchos[0]["texto"].split("\n"), ganchos[0]["destaque"],
                                 escala=ganchos[0]["escala"], y=ganchos[0]["y"]))[..., 3]
    linhas, colunas = np.where(g.max(axis=1) > 0)[0], np.where(g.max(axis=0) > 0)[0]
    webcam = tl["apresentador"]["live"]["cam_altura"] * 1920
    leg = np.array(graficos.legenda(["PALAVRA", "COMPRIDA", "DEMAIS"], 1))[..., 3]
    topo_da_legenda = np.where(leg.max(axis=1) > 0)[0].min()
    assert linhas.min() > webcam + 3 and linhas.max() < topo_da_legenda - 100
    assert colunas.min() >= 20 and colunas.max() <= 1060
    # e o render desenha ele
    assert any(k[0] == "titulo" for _, _, _, k in s7_render.elementos(tl))


def test_todos_os_ganchos_cabem_na_tela():
    todos = [g for _, op, _ in postagem.GANCHOS for g in op] + postagem.GANCHOS_PADRAO + postagem.GANCHOS_PERGUNTA
    for g in todos:
        linhas, cor = s6_montagem.linhas_do_gancho(g)
        assert 1 <= len(linhas) <= 2 and all(len(x) <= 26 for x in linhas), g
        assert cor and all(ord(c) < 0x2000 for x in linhas for c in x)          # sem emoji: a fonte não tem
        a = np.array(graficos.titulo(linhas, cor, escala=1.4, y=0.32))[..., 3]
        assert np.where(a.max(axis=0) > 0)[0].max() <= 1060, g


def test_gancho_pode_ser_desligado(tmp_path):
    tl = _live("Olha a viatura vindo! Foge!")
    tl["estilo"]["gancho_tela"] = False
    s6_montagem.executar(_Ctx(tl, tmp_path))
    assert not [f for f in timeline.faixa(tl, "destaques")["clipes"] if f["tipo"] == "gancho"]


def test_a_tela_conhece_o_tipo_gancho():
    assert "gancho" in estilos.FX_TIPOS
