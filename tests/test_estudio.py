"""Testes do Sistema de Cortes: o modelo, a lógica de cada etapa, a API e um render
de verdade de um clipe curto (FFmpeg)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from backend import config, efeitos, events, graficos, sintese, texto, timeline  # noqa: E402
from backend.pipeline import s1_audio, s2_roteiro, s5_legendas, s7_render  # noqa: E402


def test_mapa_de_cortes_vai_e_volta_e_encaixa():
    c = timeline.Cortes([(1.0, 3.0), (5.0, 6.5)])
    assert c.duracao == pytest.approx(3.5)
    assert c.para_saida(2.0) == pytest.approx(1.0)
    assert c.para_saida(5.5) == pytest.approx(2.5)
    assert c.para_saida(4.0) is None                        # dito numa pausa cortada
    assert c.para_saida_proximo(4.0) == pytest.approx(2.0)  # encaixa na borda mantida mais próxima
    assert c.para_fonte(2.5) == pytest.approx(5.5)
    clips = c.clipes()
    assert [(x["inicio"], x["fim"], x["fonte_in"]) for x in clips] == [(0.0, 2.0, 1.0), (2.0, 3.5, 5.0)]


def test_trechos_mantidos_cortam_pausas_longas_e_caem_no_quadro():
    palavras = [{"p": "oi", "i": 0.5, "f": 0.8}, {"p": "tudo", "i": 0.9, "f": 1.2},
                {"p": "bem", "i": 3.0, "f": 3.4}]
    p = {"silencio_min": 0.45, "respiro": 0.1, "cortar_silencios": True}
    r = s2_roteiro._regioes(palavras, [], [(0.5, 3.4)], p, 5.0)
    assert len(r) == 2                                       # a pausa de 1,8 s sumiu
    for a, b in r:
        assert abs(a * 30 - round(a * 30)) < 1e-6 and abs(b * 30 - round(b * 30)) < 1e-6


def test_regioes_de_fala_acham_a_voz():
    sr = 16000
    sinal = np.zeros(sr * 4, dtype=np.float32) + np.random.default_rng(1).normal(0, 0.002, sr * 4).astype(np.float32)
    t = np.arange(sr) / sr
    sinal[sr:2 * sr] += 0.4 * np.sin(2 * np.pi * 220 * t)
    r = s1_audio.regioes_de_fala(sinal, sr)
    assert len(r) == 1 and 0.9 <= r[0][0] <= 1.05 and 2.0 <= r[0][1] <= 2.25


def test_legendas_quebram_na_pontuacao_pausas_e_tamanho():
    ws = [{"p": p, "i": i * 0.3, "f": i * 0.3 + 0.25} for i, p in enumerate("Olá, tudo bem com você hoje?".split())]
    ws.append({"p": "Depois", "i": 3.0, "f": 3.3})
    b = s5_legendas.blocos(ws, 3)
    assert b[0]["texto"] == "Olá"                             # a vírgula fecha um bloco (e some)
    assert all(len(x["palavras"]) <= 3 for x in b)
    assert b[-1]["texto"] == "Depois"                         # a pausa longa começa outro
    assert all(a["fim"] <= c["inicio"] + 1e-9 for a, c in zip(b, b[1:]))


def test_assuntos_e_titulos_pela_heuristica():
    frases = texto.frases([{"p": p, "i": i * 0.4, "f": i * 0.4 + 0.3} for i, p in enumerate(
        ("Hoje a inteligência artificial edita vídeos. " * 3 + "Então comenta aqui embaixo agora.").split())])
    secoes = s2_roteiro._heuristica(frases, 20)
    assert secoes[0]["titulo"] == "Gancho"
    assert s2_roteiro._titulo(["artificial", "inteligência"], "a inteligência artificial edita") == "Inteligência artificial"


def test_dados_do_evento_congelam_e_ids_nunca_sao_trocados(tmp_path):
    bus = events.Barramento()
    bus.abrir_arquivo(tmp_path / "ev.jsonl", limpar=True)
    vivo = {"a": [1]}
    ev = bus.publicar("estado", "karen", timeline=vivo, id="nao-pode")
    vivo["a"].append(2)
    assert bus.todos()[0]["timeline"] == {"a": [1]}           # mudanças depois não vazam
    assert isinstance(ev["id"], int)
    linhas = (tmp_path / "ev.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(linhas[0])["timeline"] == {"a": [1]}


def test_estados_de_sobreposicao_juntam_e_surgem():
    tl = {"projeto": {"duracao": 3.0}, "faixas": [
        {"id": "cenas", "clipes": [{"inicio": 1.0, "fim": 2.0}]},
        {"id": "legendas", "clipes": [{"id": "l1", "inicio": 0.0, "fim": 1.0, "texto": "oi gente",
                                       "palavras": [{"p": "oi", "i": 0.0, "f": 0.4}, {"p": "gente", "i": 0.4, "f": 1.0}]}]},
        {"id": "destaques", "clipes": [{"id": "x1", "tipo": "flash", "inicio": 1.0, "fim": 1.2}]},
        {"id": "apresentador", "clipes": []}, {"id": "audio", "clipes": []}]}
    sts = s7_render.estados(s7_render.elementos(tl), 3.0)
    assert sts[0][0] == 0 and sts[-1][1] == 3.0
    assert all(a < b for a, b, _ in sts) and all(x[1] == y[0] for x, y in zip(sts, sts[1:]))
    chaves = [k for _, _, ks in sts for k in ks]
    assert ("leg", "l1", 0, 1.14) in chaves and ("pip",) in chaves and ("flash", 0.85) in chaves


def test_enquadramento_segue_o_rosto():
    cw, ch, cx, cy = s7_render.enquadrar(1920, 1080, [0.1, 0.2, 0.1, 0.3])
    assert (cw, ch) == (608, 1080) and cx == 0               # rosto perto da borda esquerda: o recorte para no 0
    cw, ch, cx, cy = s7_render.enquadrar(1920, 1080, [0.45, 0.2, 0.1, 0.3])
    assert abs((cx + cw / 2) - 0.5 * 1920) < 4
    pw, ph, px, py = s7_render.recorte_pip(1280, 720, [0.35, 0.22, 0.14, 0.29])
    assert pw / ph == pytest.approx(405 / 480, abs=0.02) and 0 <= px <= 1280 - pw


def test_graficos_desenham_em_quadro_transparente():
    img = graficos.legenda(["ESSA", "IA", "EDITA"], 1, "bloco")
    assert img.size == (1080, 1920) and img.getpixel((5, 5))[3] == 0
    assert img.getbbox() is not None
    for f in (graficos.selo("HORAS"), graficos.carimbo("LIXO!"), graficos.titulo(["Linha um", "linha dois"], "dois")):
        assert f.getbbox() is not None


def test_trilha_e_efeitos_feitos_no_pc(tmp_path):
    m = sintese.trilha(3.0)
    assert m.shape[1] == 2 and abs(m).max() <= 0.51
    origem = efeitos.gerar("whoosh", tmp_path / "w.wav")
    assert origem in ("earshot", "síntese local") and (tmp_path / "w.wav").stat().st_size > 1000


def test_openverse_search_parses_results(monkeypatch):
    resposta = {"results": [{"title": "Calm", "creator": "Ana", "license": "by", "license_version": "4.0",
                             "url": "https://cdn.example/calm.mp3", "duration": 95000, "filetype": "mp3",
                             "attribution": "\"Calm\" by Ana, CC BY 4.0"}]}

    class R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(resposta).encode()

    monkeypatch.setattr(efeitos.urllib.request, "urlopen", lambda req, timeout=20: R())
    r = efeitos.buscar_openverse("lofi")
    assert r[0]["licenca"] == "CC BY 4.0" and r[0]["duracao"] == 95 and "Ana" in r[0]["credito"]


def test_api_edita_um_bloco_e_transmite(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend import server
    from backend.sessao import SESSAO
    monkeypatch.setattr(config, "DATA", tmp_path)
    SESSAO.abrir({**timeline.carregar_projeto(), "nome": "teste api"})
    tl = timeline.novo_timeline(SESSAO.projeto, {"duracao": 10})
    tl["projeto"]["duracao"] = 10.0
    timeline.faixa(tl, "legendas")["clipes"].append({"id": "l1", "inicio": 1.0, "fim": 2.0, "texto": "oi", "palavras": []})
    SESSAO.tl = tl
    c = TestClient(server.criar_app())
    assert c.get("/api/estado").json()["timeline"]["projeto"]["duracao"] == 10.0
    r = c.patch("/api/clipe", json={"faixa": "legendas", "id": "l1", "mudancas": {"texto": "olá gente", "fim": 2.5}},
                headers={"X-Agente": "claude"})
    assert r.status_code == 200 and r.json()["clipe"]["palavras"][1]["p"] == "gente"
    ultimo = events.BUS.todos()[-1]
    assert ultimo["tipo"] == "clipe_mudou" and ultimo["agente"] == "claude"
    assert c.patch("/api/clipe", json={"faixa": "legendas", "id": "l1", "mudancas": {"fim": 1.01}}).status_code == 400
    assert c.get("/media/../backend/config.py").status_code == 404
    assert c.get("/api/codigo/render").json()["arquivo"].endswith("s7_render.py")


@pytest.mark.skipif(not os.environ.get("ESTUDIO_RENDER_TESTE", "1") == "1", reason="render test off")
def test_demonstracao_renderiza_um_video_vertical_de_verdade(tmp_path, monkeypatch):
    """O pipeline inteiro na mídia da demonstração, sem tela: um mp4 1080x1920 30 fps a -14 LUFS."""
    r = subprocess.run([sys.executable, "-m", "backend", "--demo", "--headless"], cwd=RAIZ, capture_output=True,
                       text=True, timeout=900)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    saida = max(config.OUTPUT.glob("demonstracao-*/**/*.mp4"), key=lambda v: v.stat().st_mtime)
    info = __import__("backend.ffmpeg", fromlist=["info"]).info(saida)
    assert (info["largura"], info["altura"], info["fps"]) == (1080, 1920, 30.0) and info["tem_audio"]
    from backend.pipeline.s4_trilha import medir_lufs
    assert abs(medir_lufs(saida) - (-14)) < 1.5


def test_cortes_escolhe_os_melhores_sem_sobrepor():
    from backend import cortes
    palavras, t = [], 0.0
    falas = ["Você sabia que 90% das pessoas erram isso?", "então tipo assim né", "O segredo é simples e rápido.",
             "hum", "Nunca faça esse erro horrível no seu vídeo!", "e aí pessoal tudo bem"] * 6
    for frase in falas:
        for p in frase.split():
            palavras.append({"p": p, "i": round(t, 2), "f": round(t + 0.3, 2)})
            t += 0.33
        t += 0.9
    total = t
    escolhidos = cortes.escolher(palavras, 3, 20, total)
    assert len(escolhidos) == 3
    for a, b in zip(escolhidos, escolhidos[1:]):
        assert a["fim"] <= b["ini"]
    for e in escolhidos:
        assert 8 <= e["fim"] - e["ini"] <= 30
    # sem fala: divide em partes iguais
    iguais = cortes.escolher([], 3, 30, 300)
    assert [round(e["ini"]) for e in iguais] == [0, 100, 200]


def test_sub_projeto_do_corte():
    from backend import cortes
    proj = {"nome": "Live longa", "entrada": "input/video.mp4", "estilo": {"legenda": "neon"}, "audio": {},
            "cortes": {"quantidade": 3, "duracao": 45}}
    sub = cortes.sub_projeto(proj, {"n": 2, "arquivo": "/x/corte_2.mp4", "transcricao": "/x/corte_2.json"})
    assert sub["nome"] == "Live longa · corte 2" and sub["entrada"] == "/x/corte_2.mp4"
    assert sub["cortes"]["quantidade"] == 1 and sub["estilo"] == {"legenda": "neon"}
    assert proj["entrada"] == "input/video.mp4"


def test_grafo_do_codigo_sem_codegraph(monkeypatch, tmp_path):
    from backend import grafo
    monkeypatch.setattr(grafo, "BANCO", tmp_path / "nao-existe.db")
    g = grafo.grafo()
    assert g["fonte"] == "varredura" and len(g["nos"]) > 50 and g["arestas"]
    nomes = {n["nome"] for n in g["nos"]}
    assert {"executar", "grafo.py"} <= nomes


def test_configuracoes_do_projeto(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from backend import config, server
    from backend.sessao import SESSAO
    monkeypatch.setattr(config, "PROJETO_PADRAO", tmp_path / "project.json")
    SESSAO.abrir_padrao()
    c = TestClient(server.criar_app())
    r = c.patch("/api/projeto", json={"idioma": "auto", "whisper_modelo": "medium", "audio": {"alvo_lufs": -16}})
    assert r.status_code == 200
    assert r.json()["projeto"]["idioma"] is None and r.json()["projeto"]["whisper_modelo"] == "medium"
    salvo = json.loads((tmp_path / "project.json").read_text(encoding="utf-8"))
    assert salvo["whisper_modelo"] == "medium" and salvo["audio"]["alvo_lufs"] == -16
    assert c.patch("/api/projeto", json={"whisper_modelo": "gigante"}).status_code == 400
    assert c.patch("/api/projeto", json={"audio": {"alvo_lufs": 3}}).status_code == 400
    assert c.post("/api/abrir-pasta", json={"pasta": "../../etc"}).status_code == 400


def test_api_so_atende_este_computador():
    from fastapi.testclient import TestClient
    from backend import server
    c = TestClient(server.criar_app())
    assert c.get("/api/grafo").status_code == 200
    # DNS rebinding: outro nome de site apontando para 127.0.0.1
    assert c.get("/api/estado", headers={"Host": "ataque.com:3010"}).status_code == 403
    # CSRF: página de outro site tentando mudar algo
    assert c.post("/api/parar", headers={"Origin": "https://site-mau.com"}, content="{}").status_code == 403
    assert c.patch("/api/projeto", headers={"Sec-Fetch-Site": "cross-site"}, json={}).status_code == 403
    assert c.post("/api/parar", headers={"Origin": "null"}, content="{}").status_code == 403
    # a própria tela do sistema continua funcionando
    assert c.post("/api/parar", headers={"Origin": "http://localhost:3010", "Sec-Fetch-Site": "same-origin"}).status_code == 200
    # arquivos fora das pastas de mídia
    for ruim in ("/media/../.env", "/media/%2e%2e/backend/server.py", "/media/.env", "/media/data/../.env"):
        assert c.get(ruim).status_code == 404, ruim


def test_openverse_so_baixa_https(tmp_path):
    from backend import efeitos
    for ruim in ("file:///etc/passwd", "ftp://x/a.mp3", "http://exemplo.com/a.mp3"):
        with pytest.raises(ValueError):
            efeitos.baixar(ruim, tmp_path / "a.mp3")


def test_editor_profissional_gancho_vicios_e_ritmo():
    from backend import editor
    assert editor.e_saudacao("E aí pessoal, tudo bem?") and editor.e_saudacao("Bom dia, galera")
    assert not editor.e_saudacao("Oito dicas que ninguém te conta")
    limpas, tirados = editor.tirar_vicios([{"p": p, "i": i, "f": i + 0.3} for i, p in enumerate(["Hum,", "o", "segredo", "ééé", "é", "simples."])])
    assert [w["p"] for w in tirados] == ["Hum,", "ééé"] and [w["p"] for w in limpas] == ["o", "segredo", "é", "simples."]
    frases = [{"i": 0.0, "f": 1.5, "texto": "E aí pessoal, tudo bem?"}, {"i": 1.8, "f": 6.0, "texto": "Hoje eu mostro o segredo."},
              {"i": 6.2, "f": 20.0, "texto": "Funciona assim."}]
    assert editor.frases_do_gancho(frases, 20.0) == 1
    # zoom alternado nos cortes secos e nenhum trecho parado maior que o limite
    ap = [{"inicio": a, "fim": b} for a, b in [(0, 2), (2, 4.5), (4.5, 7), (7, 20)]]
    zooms = editor.zooms_de_ritmo(ap, [], [], 20.0)
    assert any(z["label"] == "Zoom no corte seco" and z["inicio"] == 2 for z in zooms)
    assert any(z["label"] == "Zoom de ritmo" for z in zooms)


def test_live_webcam_em_cima_sem_o_fundo():
    from backend import webcam
    rosto = [0.75, 0.72, 0.05, 0.09]                      # rosto pequeno num vídeo deitado = live
    assert webcam.formato(1920, 1080, rosto) == "live"
    assert webcam.formato(1920, 1080, [0.4, 0.2, 0.15, 0.4]) == "cheio"   # pessoa falando de perto
    assert webcam.formato(1080, 1920, rosto) == "cheio"
    cam = [0.684, 0.657, 0.292, 0.292]
    lay = webcam.layout_live(1920, 1080, rosto, cam)
    x, y, l, a = lay["cam"]
    # o recorte da webcam fica dentro da caixa dela: nada do fundo em volta
    assert x >= cam[0] - 1e-3 and y >= cam[1] - 1e-3
    assert x + l <= cam[0] + cam[2] + 1e-3 and y + a <= cam[1] + cam[3] + 1e-3
    assert (l * 1920) / (a * 1080) == pytest.approx(1080 / (lay["cam_altura"] * 1920), rel=0.02)
    assert 0.28 <= lay["cam_altura"] <= 0.5
    tx, _, tl_, _ = lay["tela"]
    assert tx + tl_ <= cam[0] + 1e-3 or tx >= cam[0] + cam[2] - 1e-3     # a tela de baixo foge da webcam
    pw, ph, px, py = s7_render.recorte_pip(1920, 1080, rosto, cam)
    assert px >= cam[0] * 1920 - 2 and px + pw <= (cam[0] + cam[2]) * 1920 + 2


def test_sem_cena_inventada_nem_selo_solto():
    from backend.pipeline import s3_cenas, s6_montagem
    import inspect
    assert "graficos.cena(" not in inspect.getsource(s3_cenas)
    assert timeline.PROJETO_PADRAO["estilo"]["selos"] is False
    assert 'estilo.get("selos", False)' in inspect.getsource(s6_montagem)


def test_titulo_para_postar_sem_modelo(tmp_path, monkeypatch):
    from backend import llm, postagem
    monkeypatch.setattr(llm, "provedor", lambda: "none")
    fala = "Mano a polícia tá vindo, bora fugir! Cinco estrelas agora."
    tl = {"projeto": {"nome": "live gta6 parte 2"}, "cortes": [[0.0, 5.0]], "roteiro": {},
          "transcricao": {"palavras": [{"p": p, "i": k * 0.3, "f": k * 0.3 + 0.25} for k, p in enumerate(fala.split())]
                          + [{"p": "cortado", "i": 9.0, "f": 9.2}]}}
    post = postagem.gerar(tl, {"nome": "live gta6 parte 2", "n_corte": 1})   # jogo achado no nome do arquivo
    assert post["titulo"].startswith("GTA 6 GAMEPLAY: ") and post["jogo"] == "GTA 6"
    assert any(x in post["titulo"] for x in ("POLÍCIA", "FUG"))                 # gancho do momento: fuga
    assert post["hashtags"][:2] == ["#gta6", "#gta6gameplay"] and "#shorts" in post["hashtags"]
    for rede in ("instagram", "youtube", "tiktok"):                           # pedido do dono: até 100 caracteres
        assert len(post[rede]) <= 100 and "#gta6" in post[rede] and post[rede].count("#") >= 4
    assert "#shorts" in post["youtube"] and "#fyp" in post["tiktok"] and post["instagram"] != post["youtube"]
    assert post["titulo"].endswith("#gta6 #shorts") and len(post["titulo"]) <= 100
    # o jogo digitado na janela Novo vídeo manda, e cortes diferentes ganham ganchos diferentes
    outro = postagem.gerar(tl, {"jogo": "Minecraft", "n_corte": 2})
    assert outro["titulo"].startswith("MINECRAFT GAMEPLAY: ") and "#minecraft" in outro["hashtags"]
    assert outro["titulo"].split(": ", 1)[1] != post["titulo"].split(": ", 1)[1]
    arq = postagem.salvar(post, tmp_path / "corte_1.mp4")
    txt = arq.read_text(encoding="utf-8")
    assert arq.name == "corte_1.txt" and post["titulo"] in txt
    assert post["instagram"] in txt and post["youtube"] in txt and post["tiktok"] in txt


def test_corte_de_60s_sai_com_60s_depois_de_tirar_as_pausas():
    """Live cheia de pausas: o corte pedido com 60 s tem que durar ~60 s no vídeo final."""
    import random
    from backend import cortes
    rnd = random.Random(7)
    palavras, t = [], 0.0
    for k in range(400):                                   # ~400 frases com pausas longas, como numa live
        n = rnd.randint(4, 12)
        for j in range(n):
            fim = "." if j == n - 1 else ""
            palavras.append({"p": f"palavra{j}{fim}", "i": round(t, 2), "f": round(t + 0.28, 2)})
            t += 0.28 + rnd.choice([0.05, 0.1, 0.2, 0.6])   # às vezes uma pausa no meio da frase
        t += rnd.uniform(0.8, 3.5)                          # pausa entre frases
    p = {"silencio_min": 0.35, "respiro": 0.10, "cortar_silencios": True}
    for e in cortes.escolher(palavras, 5, 60, t):
        manter = [(e["ini"], e["fim"])]
        regioes = s2_roteiro._regioes(palavras, [], manter, p, t)
        final = sum(b - a for a, b in regioes)
        assert 55 <= final <= 72, final
        assert e["fim"] - e["ini"] > 70                    # do bruto sai bem mais que 60 s, por causa das pausas


def test_texto_para_postar_nunca_tem_palavrao(monkeypatch):
    from backend import llm, postagem
    assert postagem.tem_palavrao("que PORRA é essa") and postagem.tem_palavrao("Caralhoo mano")
    assert not postagem.tem_palavrao("GTA 6 GAMEPLAY: FUGA INSANA DA POLÍCIA 🚓")
    assert not postagem.tem_palavrao("vamos curtir a culinária")       # "cu" só conta como palavra inteira
    fala = "Caralho mano a polícia chegou. Que merda, bora fugir agora. Consegui escapar da viatura!"
    tl = {"projeto": {"nome": "live gta6"}, "cortes": [], "roteiro": {},
          "transcricao": {"palavras": [{"p": p, "i": k * 0.3, "f": k * 0.3 + 0.25} for k, p in enumerate(fala.split())]}}
    monkeypatch.setattr(llm, "provedor", lambda: "none")
    post = postagem.gerar(tl, {"nome": "live gta6"})
    assert not postagem.tem_palavrao(post["texto"]) and post["titulo"].startswith("GTA 6 GAMEPLAY")
    # o modelo de IA escreveu palavrão: o sistema troca pelo gancho das regras locais
    monkeypatch.setattr(llm, "provedor", lambda: "gemini")
    monkeypatch.setattr(llm, "pedir_json", lambda *a: {"gancho": "QUE PORRA FOI ESSA 😱", "descricao": "Mó merda",
                                                         "hashtags": ["#caralho"]})
    post = postagem.gerar(tl, {"nome": "live gta6"})
    assert not postagem.tem_palavrao(post["texto"]) and post["titulo"].startswith("GTA 6 GAMEPLAY: ")


def test_cada_corte_tem_pasta_com_video_e_texto(tmp_path, monkeypatch):
    from backend import entrega, postagem
    monkeypatch.setattr(config, "OUTPUT", tmp_path)
    post = {"titulo": "GTA 6 GAMEPLAY: ESSE FINAL FOI CRUEL 💀", "descricao": "d", "hashtags": ["#gta6"], "texto": "t"}
    proj = {"nome": "deu tudo errado gta 6 parte 4", "n_corte": 1, "pasta_saida": "deu-tudo-errado_20261130-1655"}
    pasta, nome = entrega.preparar(proj, post)
    assert pasta.parent.name == "deu-tudo-errado_20261130-1655"
    assert pasta.name == "Corte 01"                                             # pasta curta: o título vai no arquivo
    assert nome == "GTA 6 GAMEPLAY ESSE FINAL FOI CRUEL.mp4"                     # sem emoji nem ":" (Windows)
    (pasta / nome).write_bytes(b"x")
    postagem.salvar(post, pasta / nome, ["Trilha: X (CC BY)"])
    assert sorted(p.name for p in pasta.iterdir()) == [nome, nome.replace(".mp4", ".txt")]
    assert "Trilha: X" in (pasta / nome.replace(".mp4", ".txt")).read_text(encoding="utf-8")
    outra, _ = entrega.preparar(proj, post)                                   # mesmo título: não sobrescreve
    assert outra.name.endswith("(2)")


def test_biblioteca_lista_videos_com_titulo_e_legenda(tmp_path, monkeypatch):
    from backend import biblioteca, postagem
    monkeypatch.setattr(config, "RAIZ", tmp_path)
    monkeypatch.setattr(config, "OUTPUT", tmp_path / "output")
    pasta = tmp_path / "output" / "live-gta6_20261130-1655" / "Corte 02 - GTA 6 GAMEPLAY FUGA INSANA"
    pasta.mkdir(parents=True)
    video = pasta / "GTA 6 GAMEPLAY FUGA INSANA.mp4"
    video.write_bytes(b"x")
    post = {"titulo": "GTA 6 GAMEPLAY: FUGA INSANA 🚓", "instagram": "Fuga insana 🚓 Segue! #gta6 #reels",
            "youtube": "Fuga insana 🚓 Se inscreve! #shorts #gta6"}
    postagem.salvar(post, video)
    (tmp_path / "output" / "antigo.mp4").write_bytes(b"x")                 # vídeo solto de versão antiga
    vs = biblioteca.listar()
    assert len(vs) == 2
    v = next(x for x in vs if x["corte"])
    assert v["corte"] == 2 and v["titulo"] == post["titulo"] and v["grupo"] == "live-gta6_20261130-1655"
    assert v["instagram"] == post["instagram"] and v["youtube"] == post["youtube"]
    assert "%20" in v["url"] and v["url"].startswith("/media/output/")
    assert biblioteca.pasta_segura(v["pasta"]) == pasta.resolve()
    assert biblioteca.pasta_segura("../../") is None                         # nunca fora de output/


def test_cortes_vao_para_as_partes_de_acao(tmp_path):
    """Pedido do dono: num vídeo longo, os cortes caem no tiroteio, não na conversa calma."""
    import wave
    from backend import cortes
    sr = 16000
    t = np.arange(sr * 120) / sr
    rng = np.random.default_rng(1)
    x = 0.02 * rng.standard_normal(len(t)) + 0.05 * np.sin(2 * np.pi * 180 * t) * (np.sin(2 * np.pi * 0.3 * t) > 0)
    for c in rng.uniform(70, 95, 60):                                       # tiros entre 70 e 95 s
        i, n = int(c * sr), int(0.08 * sr)
        x[i:i + n] += 0.8 * rng.standard_normal(n) * np.exp(-np.linspace(0, 6, n))
    arq = tmp_path / "a.wav"
    with wave.open(str(arq), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    mapa = cortes.mapa_de_acao(arq)
    assert np.mean(mapa[72:94]) > 0.6 > 0.3 > np.mean(mapa[10:60])
    palavras, tt = [], 0.0                                                    # fala corrida o vídeo todo
    while tt < 118:
        for k in range(6):
            palavras.append({"p": "palavra" + ("." if k == 5 else ""), "i": round(tt, 2), "f": round(tt + 0.25, 2)})
            tt += 0.3
        tt += 0.4
    e = cortes.escolher(palavras, 1, 20, 120, acao=mapa)[0]
    assert 68 <= e["ini"] and e["fim"] <= 98
    sem_fala = cortes.escolher([], 1, 20, 120, acao=mapa)[0]                   # sem transcrição: só o som
    assert 65 <= sem_fala["ini"] <= 80


def test_caminho_do_video_nunca_passa_do_limite_do_windows(tmp_path, monkeypatch):
    """No PC do dono o render falhava no fim: pasta em Downloads + títulos compridos > 260 caracteres."""
    from backend import entrega
    funda = tmp_path / "Users" / "Nome.Do.Usuario.PC" / "Downloads" / "Sistema-De-Cortes-main" / "Sistema-De-Cortes-main" / "output"
    monkeypatch.setattr(config, "OUTPUT", funda)
    post = {"titulo": "GTA 6 GAMEPLAY: NÃO ACREDITEI NO QUE ACONTECEU NESSA FUGA DA POLÍCIA COM CINCO ESTRELAS 😱 #gta6 #shorts"}
    proj = {"nome": "GTA 6 A RPG escondida e o LABORATÓRIO no fundo do mar (2K 60) parte 6 · corte 3", "n_corte": 3,
            "pasta_saida": entrega.pasta_da_rodada({"nome": "GTA 6 A RPG escondida e o LABORATÓRIO no fundo do mar"})}
    pasta, nome = entrega.preparar(proj, post)
    assert len(str((pasta / nome).resolve())) <= entrega.CAMINHO_MAX
    assert pasta.name.startswith("Corte 03") and nome.endswith(".mp4") and pasta.is_dir()


def test_biblioteca_aprovar_e_marcar_publicado(tmp_path, monkeypatch):
    from backend import biblioteca
    monkeypatch.setattr(config, "RAIZ", tmp_path)
    monkeypatch.setattr(config, "OUTPUT", tmp_path / "output")
    pasta = tmp_path / "output" / "live_20261207-1000" / "Corte 01"
    pasta.mkdir(parents=True)
    (pasta / "GTA 6 GAMEPLAY TIROTEIO INSANO.mp4").write_bytes(b"x")
    v = biblioteca.listar()[0]
    assert v["situacao"] == "revisar" and v["chave"] == "live_20261207-1000/Corte 01/GTA 6 GAMEPLAY TIROTEIO INSANO.mp4"
    biblioteca.marcar(v["chave"], "aprovado")
    assert biblioteca.listar()[0]["situacao"] == "aprovado"
    biblioteca.marcar(v["chave"], "publicado")
    v = biblioteca.listar()[0]
    assert v["situacao"] == "publicado" and v["marcado_em"]
    biblioteca.marcar(v["chave"], "revisar")                                 # voltar atrás
    assert biblioteca.listar()[0]["situacao"] == "revisar"
    assert len(biblioteca.listar()) == 1                                     # o arquivo escondido não vira vídeo
    with pytest.raises(FileNotFoundError):
        biblioteca.marcar("../../fora.mp4", "aprovado")                      # nunca fora de output/
    with pytest.raises(ValueError):
        biblioteca.marcar(v["chave"], "apagado")


def test_arquivos_da_tela_nao_ficam_presos_no_cache():
    """Depois de atualizar o programa, o navegador tem que buscar o .js novo (senão o Aprovar não funciona)."""
    from fastapi.testclient import TestClient
    from backend.server import criar_app
    c = TestClient(criar_app())
    r = c.get("/web/js/biblioteca.js")
    assert r.status_code == 200 and r.headers.get("cache-control") == "no-cache"
    assert "situacao" in c.get("/web/js/api.js").text
