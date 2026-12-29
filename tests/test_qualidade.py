"""Testes da qualidade dos cortes: a escolha do momento, o começo e o fim, a fatia do jogo e o gosto do dono."""
import json

import numpy as np
import pytest

from backend import acompanhar, config, cortes, ffmpeg, gosto, reacao, sintese, timeline, webcam
from backend.pipeline import s2_roteiro


def _fala(ini, texto, passo=0.3):
    return [{"p": p, "i": round(ini + k * passo, 2), "f": round(ini + k * passo + passo - 0.05, 2)} for k, p in enumerate(texto.split())]


def _n(texto):
    return [cortes._norm(p) for p in texto.split()]


# ---- etapa 1: a escolha do momento ------------------------------------------------
def test_palavra_parecida_nao_conta_como_acao():
    assert cortes._palavras_de_acao(_n("correto motorista armário balanço matemática correio bancada motivo")) == 0
    assert cortes._palavras_de_acao(_n("Corre! Atira, matei! A polícia explodiu o carro.")) == 6


def test_reacoes_na_fala():
    assert reacao.contar(_n("Meu Deus, mano! Que isso? Bizarro, velho. kkkkkk")) == 4
    assert reacao.contar(_n("Nossa Senhora!")) == 1 and reacao.contar(_n("O rio passa ali, hoje tem aula.")) == 0
    assert reacao.contar(_n("bizarro " * 9)) == 3                          # repetir a palavra não é truque para ganhar nota


def _voz(segundos, tom, forca):
    t = np.arange(int(segundos * 16000)) / 16000
    onda = sum(np.sin(2 * np.pi * tom * h * t) / h for h in range(1, 8))
    return (forca * onda * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t))).astype(np.float32)


def test_grito_e_reacao_mas_tiro_e_so_barulho(tmp_path):
    som = np.tile(np.concatenate([_voz(2.0, 130, 0.04), np.zeros(8000, np.float32)]), 24)     # 60 s de fala normal
    som[20 * 16000:23 * 16000] = _voz(3.0, 330, 0.16)                                        # grito aos 20 s
    som[40 * 16000:44 * 16000] += 0.5 * np.random.default_rng(1).standard_normal(4 * 16000)   # tiroteio aos 40 s
    sintese.salvar_wav(tmp_path / "s.wav", som, 16000)
    m = reacao.mapa_de_reacao(tmp_path / "s.wav")
    assert len(m) == 60 and max(m[20:23]) > 0.9
    assert max(m[41:43]) < 0.3 and max(m[2:18]) < 0.3
    assert cortes.mapa_de_acao(tmp_path / "s.wav")[42] > 0.5               # o tiroteio continua contando, mas como ação
    assert reacao.mapa_de_reacao(tmp_path / "nada.wav") == []


def _live():
    """0-60 s conversa; 60-100 tiroteio com fala morna; 100-160 conversa; 160-200 jogo calmo e ele rindo; 200-260 conversa."""
    ws = []
    for t in range(0, 260, 4):
        frase = "Agora a gente vai andando por esse lado aqui."
        if 160 <= t < 200:
            frase = ("Mano, olha isso, meu Deus, que genial. " if t % 8 else "Caraca, que isso, bizarro demais, velho kkkk.")
        ws += _fala(t, frase, 0.4)
    acao = [0.95 if 60 <= t < 100 else 0.1 for t in range(260)]
    reac = [0.9 if 160 <= t < 200 else 0.05 for t in range(260)]
    return ws, acao, reac


def test_cena_engracada_e_calma_ganha_de_barulho_sem_graca():
    ws, acao, reac = _live()
    um, = cortes.escolher(ws, 1, 30, 260, acao=acao, reac=reac)
    assert 156 <= um["ini"] and um["fim"] <= 204 and "reação" in cortes.por_que(um["motivos"])
    dois = cortes.escolher(ws, 2, 30, 260, acao=acao, reac=reac)
    assert any(56 <= e["ini"] < 100 for e in dois)                         # o tiroteio continua na lista: o dono quer ação


def test_a_cena_calma_tambem_e_ouvida_num_video_longo():
    from backend import transcricao
    acao, reac = [0.1] * 7200, [0.0] * 7200
    acao[1000:1600] = [0.9] * 600
    reac[5000:5030] = [1.0] * 30
    ouvidas = transcricao.janelas_para_ouvir(acao, 3, 30, 7200, reac=reac)
    assert any(a <= 5000 and b >= 5030 for a, b in ouvidas) and any(a < 1600 and b > 1000 for a, b in ouvidas)


# ---- etapa 2: o começo e o fim ----------------------------------------------------
def test_o_final_espera_a_cena_acabar():
    ws = [w for t in range(0, 100, 3) for w in _fala(t, "Vamos indo por aqui agora mesmo.", 0.4)]
    acao = [0.1] * 100
    acao[24:33] = [0.95] * 9                                               # 30 s redondos acabariam no meio do tiroteio
    fr = cortes.texto.frases(ws)
    forte = cortes.interesse(acao, [])
    no_meio = next(k for k, f in enumerate(fr) if f["f"] > 27)
    depois = next(k for k, f in enumerate(fr) if f["f"] > 34)
    assert cortes._fecho(fr[no_meio], fr[no_meio + 1], forte) < 0 < cortes._fecho(fr[depois], fr[depois + 1], forte)


def test_a_risada_depois_da_ultima_palavra_fica_no_corte():
    forte = [0.0] * 10 + [0.9, 0.9, 0.9, 0.1, 0.0]
    assert cortes._cauda(10.0, 20.0, forte, 60) == cortes.CAUDA_MAX
    assert cortes._cauda(10.0, 11.0, forte, 60) <= 0.85                    # nunca entra na próxima fala
    assert cortes._cauda(12.0, 20.0, forte, 60) == 1.0 and cortes._cauda(3.0, 20.0, forte, 60) == 0.0
    assert cortes._cauda(10.0, 20.0, forte, 10.6) == 0.5                   # nem passa do fim do vídeo


def test_a_tesoura_respeita_a_cauda(tmp_path):
    ws = _fala(0.2, "Olha isso, que coisa bizarra demais, velho.")

    class Ctx:
        def __getattr__(self, nome):
            return lambda *a, **k: None

    def rodar(cauda):
        ctx = Ctx()
        ctx.projeto = {**timeline.PROJETO_PADRAO, "cauda": cauda, "acao": {"mapa": [0.0] * 6}}
        ctx.tl = timeline.novo_timeline(ctx.projeto, {"duracao": 6.0})
        ctx.tl["transcricao"]["palavras"] = ws
        s2_roteiro.executar(ctx)
        return ctx.tl["cortes"][-1][1]

    assert rodar(1.5) - rodar(0.0) == pytest.approx(1.5, abs=0.05)
    assert rodar(30.0) <= 6.0


# ---- etapa 3: a fatia do jogo -----------------------------------------------------
def _mexe(partes):
    """partes = [(segundos, centro da ação 0..1 ou None)]"""
    m = np.full((sum(s for s, _ in partes) * acompanhar.QPS, acompanhar.LARG), 2.0, np.float32)
    k = 0
    for s, c in partes:
        if c is not None:
            x = int(c * acompanhar.LARG)
            m[k:k + s * acompanhar.QPS, max(0, x - 15):x + 15] = 400
        k += s * acompanhar.QPS
    return m


def _x(pontos, t):
    x = pontos[0][1]
    for (t0, x0), (t1, x1) in zip(pontos, pontos[1:]):
        x = x1 if t >= t1 else x0 + (x1 - x0) * (t - t0) / (t1 - t0) if t > t0 else x
    return x


def test_a_fatia_vai_atras_da_acao_e_nao_fica_balancando():
    faixa, x0, larg = (0.0, 0.55), 0.275, 0.45
    assert acompanhar.caminho(_mexe([(20, 0.5)]), [(0, 20)], x0, larg, faixa) == [[0.0, x0]]      # ação no meio: parada
    p = acompanhar.caminho(_mexe([(8, 0.5), (12, 0.9)]), [(0, 20)], x0, larg, faixa)
    assert _x(p, 3) == x0 and _x(p, 12) + larg > 0.93
    assert len(p) == 3 and p[2][0] - p[1][0] == pytest.approx(acompanhar.DESLIZE) and 6.5 < p[1][0] < 9
    balanco = _mexe([(1, 0.1), (1, 0.9)] * 10)
    assert len(acompanhar.caminho(balanco, [(0, 20)], x0, larg, faixa)) <= 1 + 2 * 8
    assert acompanhar.caminho(np.zeros((80, acompanhar.LARG), np.float32), [(0, 20)], x0, larg, faixa) == [[0.0, x0]]


def test_no_corte_seco_a_fatia_pula_junto():
    p = acompanhar.caminho(_mexe([(5, 0.5), (5, None), (6, 0.08)]), [(0, 5), (10, 16)], 0.275, 0.45, (0.0, 0.55))
    assert p[1][0] == p[2][0] == 5.0 and _x(p, 4.9) == 0.275 and _x(p, 5.0) < 0.1


def test_a_webcam_nunca_entra_na_fatia():
    tela = [0.3, 0.0, 0.45, 1.0]
    a, b = acompanhar.limites(tela, [0.0, 0.0, 0.25, 0.3])
    assert a >= 0.25 and b == pytest.approx(0.55)
    a, b = acompanhar.limites(tela, [0.78, 0.7, 0.22, 0.3])
    assert a == 0.0 and b + 0.45 <= 0.78
    assert acompanhar.limites(tela, [0.4, 0.0, 0.2, 0.3]) == (0.3, 0.3)     # já aparece: não mexe


def _video_de_live(arq, segundos=8):
    """Jogo de mentira: a câmera vira o tempo todo, o mostrador fica parado e um carro branco anda no canto direito."""
    import subprocess
    L, A, fps = 640, 360, 30
    fundo = np.random.default_rng(2).integers(40, 130, (A // 8, L // 2, 1), np.uint8).repeat(8, 0).repeat(8, 1).repeat(3, 2)
    p = subprocess.Popen([ffmpeg.binario(), "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt",
                          "bgr24", "-s", f"{L}x{A}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt",
                          "yuv420p", str(arq)], stdin=subprocess.PIPE)
    for k in range(segundos * fps):
        q = fundo[:, k * 3:k * 3 + L].copy()
        q[300:340, 180:260] = (0, 200, 255)                                 # mostrador parado
        x = 560 + int(30 * np.sin(k / 4))
        q[150:210, x - 25:x + 25] = 255
        p.stdin.write(q.tobytes())
    p.stdin.close()
    assert p.wait() == 0


def test_do_video_ao_render_o_carro_do_canto_aparece(tmp_path):
    """Lê o vídeo de verdade, desconta a virada da câmera, renderiza e confere no .mp4 pronto que o carro está na tela."""
    import cv2

    from backend.pipeline import s7_render
    from tests.test_render import _Ctx, _timeline
    arq = tmp_path / "live.mp4"
    _video_de_live(arq)
    tl = _timeline(arq, 0.0, [(1.0, 4.0), (4.5, 7.5)])
    cam = [0.0, 0.0, 0.2, 0.25]
    tl["apresentador"].update({"layout": "live", "webcam": cam, "rosto": [0.05, 0.05, 0.08, 0.1],
                               "live": {"cam_altura": 0.3, "cam": cam, "tela": [0.275, 0.0, 0.45, 1.0]}})
    sintese.salvar_wav(tmp_path / "som.wav", np.zeros((6 * 48000, 2), np.float32), 48000)

    def brancos(nome):
        s7_render.compor(_Ctx(tmp_path), tl, [], tmp_path / "som.wav", tmp_path / nome)
        video = cv2.VideoCapture(str(tmp_path / nome))
        video.set(cv2.CAP_PROP_POS_MSEC, 4500)
        ok, q = video.read()
        assert ok and q.shape == (1920, 1080, 3)
        return int((q[600:].min(axis=2) > 225).sum())

    parado = brancos("antes.mp4")
    assert acompanhar.planejar(tl) >= 1
    assert brancos("depois.mp4") > 20000 > 2000 > parado                    # parado no meio, o carro ficava de fora


def test_a_expressao_do_recorte_anda_e_pula():
    e = acompanhar.expressao([[0, 0.1], [2, 0.1], [2.7, 0.3], [5, 0.3], [5, 0.0]], 1000, 400)
    assert e.startswith("100+(200)*clip(") and "(-300)*gte(t,4.996)" in e
    assert acompanhar.expressao([[0, 0.9]], 1000, 400) == "600"             # nunca sai da tela


def test_layout_da_live_e_limites_combinam():
    rosto, cam = [0.05, 0.08, 0.08, 0.16], [0.0, 0.0, 0.22, 0.3]
    live = webcam.layout_live(1920, 1080, rosto, cam)
    a, b = acompanhar.limites(live["tela"], cam)
    assert b - a > 0.2 and a <= live["tela"][0] <= b


# ---- etapa 4: o gosto do dono -----------------------------------------------------
@pytest.fixture
def saida(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT", tmp_path)
    return tmp_path


def _rodada(pasta, nome, cortes_, aprovados):
    situ = timeline.ler_json(pasta / ".biblioteca.json", {})
    for k, m in enumerate(cortes_, 1):
        v = pasta / nome / f"Corte {k:02d}" / "v.mp4"
        gosto.registrar(v, m)
        if k in aprovados:
            situ[v.relative_to(pasta).as_posix()] = {"situacao": "aprovado"}
    (pasta / ".biblioteca.json").write_text(json.dumps(situ), encoding="utf-8")


CALMO, TIRO = {"acao": 0.1, "reacao": 0.9, "fecho": 0.5}, {"acao": 0.9, "reacao": 0.1, "fecho": 0.5}


def test_aprovar_muda_a_proxima_escolha(saida):
    assert gosto.aprender() == ({}, None)
    _rodada(saida, "live1", [CALMO, TIRO, TIRO], {1})
    assert gosto.aprender()[0] == {}                                       # um exemplo só não ensina nada
    for k in range(2, 6):
        _rodada(saida, f"live{k}", [CALMO, TIRO, TIRO], {1})
    pesos, frase = gosto.aprender()
    assert pesos["reacao"] > 1.1 and pesos["acao"] < 0.9 and "fecho" not in pesos
    assert all(0.6 <= v <= 1.4 for v in pesos.values()) and "5 vídeo" in frase and "reação" in frase
    ws, acao, reac = _live()
    reac = [0.0] * 260                                                      # sem reação no som: a ação ganha…
    fabrica, = cortes.escolher(ws, 1, 30, 260, acao=acao, reac=reac)
    com_gosto, = cortes.escolher(ws, 1, 30, 260, acao=acao, reac=reac, gostos={"palavras_acao": .6, "acao": 0.6, "palavras_reacao": 1.4})
    assert fabrica["ini"] < 100 < 130 < com_gosto["ini"]                    # …e o gosto dele vira a escolha
    assert fabrica["nota"] != com_gosto["nota"]


def test_rodada_sem_nenhum_aprovado_nao_ensina(saida):
    for k in range(6):
        _rodada(saida, f"live{k}", [CALMO, TIRO], set())
    for k in range(6, 12):
        _rodada(saida, f"live{k}", [CALMO], {1})                           # tudo aprovado: não há com o que comparar
    assert gosto.aprender() == ({}, None)


@pytest.mark.parametrize("ruim", ["{", "[]", '{"a/b": 3}', '{"a/b": {"acao": "x"}}'])
def test_arquivo_estragado_nao_para_o_sistema(saida, ruim):
    (saida / ".motivos.json").write_text(ruim, encoding="utf-8")
    assert gosto.aprender() == ({}, None)
    gosto.registrar(saida / "live" / "Corte 01" / "v.mp4", CALMO)
    gosto.registrar(saida / "live" / "v.mp4", {})
    gosto.registrar(saida.parent / "fora.mp4", CALMO)


def test_a_reacao_que_a_transcricao_pulou_e_ouvida_de_novo(monkeypatch):
    from backend import transcricao
    ws = _fala(0, "Vamos pegar a chave.") + _fala(20, "Isso é bizarro.") + _fala(40, "E agora acabou.")
    reac = [0.0] * 50
    reac[8:11] = [0.7, 1.0, 0.8]
    assert cortes.buracos_com_reacao(ws, reac, [(0, 50)]) == [(1.15, 20)]
    assert cortes.buracos_com_reacao(ws, [0.0] * 50, [(0, 50)]) == [] == cortes.buracos_com_reacao(ws, [], [(0, 50)])
    assert cortes.buracos_com_reacao(ws, reac, [(0, 5), (18, 50)]) == []    # parte que ninguém ouviu não é buraco
    monkeypatch.setattr(transcricao, "ouvir_janelas", lambda wav, j, *a, **k: (_fala(0.9, "chave") + _fala(9, "Mano, que isso!"), "pt", 0))

    class Ctx:
        projeto = {"idioma": "pt"}

        def __getattr__(self, nome):
            return lambda *a, **k: None

    novas = cortes._completar(Ctx(), "x.wav", ws, reac, [(0, 50)])
    assert [w["p"] for w in novas][3:8] == ["chave.", "Mano,", "que", "isso!", "Isso"]


def test_efeito_sonoro_na_palavra_forte_continua_funcionando():
    from backend import sonoplastia
    f = sonoplastia._palavra_forte
    assert f("matei!") and f("Caraca") and not f("correto")


def test_frase_que_a_segunda_leitura_pulou_nao_fica_sem_legenda():
    from backend import transcricao
    antes = _fala(0, "Uma frase aqui.") + _fala(3, "Agora todo mundo está vendo.") + _fala(7, "Fim da história.")
    novas = _fala(0, "Uma frase aqui!") + _fala(7, "Fim da história!")
    assert [w["p"] for w in transcricao.preencher(novas, antes)] == "Uma frase aqui! Agora todo mundo está vendo. Fim da história!".split()
    assert transcricao.preencher(antes, novas) == antes


def test_corte_nao_acaba_na_virgula_mesmo_com_pausa_depois():
    """Lista de falas com vírgula e uma pausa longa: a ideia só fecha na frase seguinte."""
    aberta = {"texto": "vídeo pronto, editado,", "i": 0.0, "f": 2.0}
    solta = {"texto": "aí eu peguei e", "i": 0.0, "f": 2.0}
    fechada = {"texto": "usando avatar.", "i": 3.8, "f": 5.0}
    depois = {"texto": "Surreal", "i": 5.3, "f": 6.0}
    assert cortes._fecho(aberta, fechada, None) < 0
    assert cortes._fecho(solta, fechada, None) < 0
    assert cortes._fecho(fechada, depois, None) > 0.3


def test_escolher_prefere_a_frase_fechada():
    palavras, t = [], 0.0
    for k in range(12):
        for p in ("olha", "essa", "parte", "do", "mapa", "aqui", "cara,"):
            palavras.append({"p": p, "i": round(t, 2), "f": round(t + 0.35, 2)})
            t += 0.4
        t += 1.0
        for p in ("ela", "fica", "do", "lado", "de", "lá."):
            palavras.append({"p": p, "i": round(t, 2), "f": round(t + 0.35, 2)})
            t += 0.4
        t += 0.3
    for alvo in (15, 20, 30):
        e = cortes.escolher(palavras, 1, alvo, t)[0]
        ultima = [w["p"] for w in palavras if w["f"] <= e["fim"] + 0.01][-1]
        assert ultima.endswith("."), (alvo, ultima)
