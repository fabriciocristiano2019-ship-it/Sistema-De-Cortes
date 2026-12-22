"""Biblioteca salva no GitHub: envio, retomada, falhas e segredo da chave (com um GitHub de mentira)."""
import json
import os
import time

import pytest
from fastapi.testclient import TestClient

from backend import biblioteca, config, nuvem, server
from tests.github_de_mentira import CHAVE, GitHub

ACORDAR, CONFERIR = nuvem.acordar, nuvem._conferir
RODADA = "gta-6-live_20261222-1030"
TXT = """TÍTULO
{titulo}

DESCRIÇÃO INSTAGRAM (até 100 caracteres)
Insta {n} #gta6 #reels

DESCRIÇÃO YOUTUBE (até 100 caracteres)
Tube {n} #gta6 #shorts

DESCRIÇÃO TIKTOK (até 100 caracteres)
Tik {n} #gta6 #fyp
"""


@pytest.fixture
def gh(tmp_path, monkeypatch):
    g = GitHub()
    (tmp_path / "output").mkdir()
    monkeypatch.setattr(config, "RAIZ", tmp_path)
    monkeypatch.setattr(config, "OUTPUT", tmp_path / "output")
    monkeypatch.setattr(nuvem, "API", g.url)
    monkeypatch.setattr(nuvem, "ENVIO", g.url)
    monkeypatch.setattr(nuvem, "PAUSA_ENTRE_TENTATIVAS", 0)
    monkeypatch.setattr(nuvem, "acordar", lambda: False)         # nos testes o envio é chamado na hora
    monkeypatch.delenv("GITHUB_BIBLIOTECA", raising=False)
    monkeypatch.delenv("GITHUB_BIBLIOTECA_REPO", raising=False)
    monkeypatch.setitem(os.environ, "no_proxy", "127.0.0.1")
    nuvem._agora.update(fase="parado", video="", feito=0.0, erro="")
    yield g
    g.fechar()
    assert g.main == {"README.md": b"o programa", "backend/x.py": b"codigo"}      # em nenhum teste o programa é mexido


def video(n, grupo=RODADA, dados=None, titulo=None, txt=True, idade=3600):
    pasta = config.OUTPUT / grupo / f"Corte {n:02d}"
    pasta.mkdir(parents=True, exist_ok=True)
    titulo = titulo or f"GTA 6 GAMEPLAY: FUGA NÚMERO {n} 🚓 #gta6 #shorts"
    arq = pasta / f"GTA 6 GAMEPLAY FUGA NÚMERO {n}.mp4"
    arq.write_bytes(dados if dados is not None else f"vídeo {n} ".encode() * 5000)
    if txt:
        arq.with_suffix(".txt").write_text(TXT.format(titulo=titulo, n=n), encoding="utf-8")
    quando = time.time() - idade + n
    os.utime(arq, (quando, quando))
    return arq


def test_salva_os_videos_os_textos_e_a_pagina(gh):
    a, b = video(1), video(2)
    e = nuvem.ligar(CHAVE)
    assert e["ligada"] and (e["salvos"], e["total"]) == (0, 2) and e["url"] == "https://github.com/dono/Sistema-De-Cortes/tree/biblioteca"
    nuvem.salvar_tudo()
    assert gh.nomes() == ["corte-01-gta-6-gameplay-fuga-numero-1.mp4", "corte-01-gta-6-gameplay-fuga-numero-1.txt",
                          "corte-02-gta-6-gameplay-fuga-numero-2.mp4", "corte-02-gta-6-gameplay-fuga-numero-2.txt"]
    assert gh.conteudo["corte-01-gta-6-gameplay-fuga-numero-1.mp4"] == a.read_bytes()
    assert gh.conteudo["corte-02-gta-6-gameplay-fuga-numero-2.txt"] == b.with_suffix(".txt").read_bytes()
    assert list(gh.lancamentos) == [RODADA] and gh.lancamentos[RODADA]["name"] == "gta 6 live · 22/12/2026 10:30"
    pagina = gh.texto("README.md")
    assert "2 vídeo(s) salvos" in pagina and "Insta 1 #gta6 #reels" in pagina and "Tik 2 #gta6 #fyp" in pagina
    assert f"https://github.com/dono/Sistema-De-Cortes/releases/download/{RODADA}/corte-01-gta-6-gameplay-fuga-numero-1.mp4" in pagina
    e = nuvem.estado()
    assert e["salvos"] == e["total"] == 2 and e["faltam_mb"] == 0
    assert set(e["links"]) == {v["chave"] for v in biblioteca.listar()}


def test_segunda_vez_nao_envia_nada_de_novo(gh):
    video(1)
    nuvem.ligar(CHAVE)
    nuvem.salvar_tudo()
    commits, antes = gh.commits, len(gh.pedidos)
    nuvem.salvar_tudo()
    assert gh.commits == commits and not [p for p, _ in gh.pedidos[antes:] if not p.startswith("GET ")]


def test_aprovar_muda_a_pagina_sem_reenviar_o_video(gh):
    video(1)
    nuvem.ligar(CHAVE)
    nuvem.salvar_tudo()
    assert "## Para revisar" in gh.texto("README.md")
    biblioteca.marcar(biblioteca.listar()[0]["chave"], "aprovado")
    antes = len(gh.pedidos)
    nuvem.salvar_tudo()
    assert "## Aprovados, prontos para postar" in gh.texto("README.md") and "## Para revisar" not in gh.texto("README.md")
    assert not [p for p, _ in gh.pedidos[antes:] if p.startswith("POST ")]


@pytest.mark.parametrize("falha", ["cair", "sumir", "estragar", 500, 502, 503])
def test_internet_ruim_no_meio_do_envio(gh, falha):
    arq = video(1, dados=os.urandom(900_000))
    nuvem.ligar(CHAVE)
    gh.falhar(r"POST .*/assets", falha)
    nuvem.salvar_tudo()
    assert len(gh.nomes()) == 2 and len(gh.ativos) == 2          # nada repetido, nada pela metade
    assert gh.conteudo["corte-01-gta-6-gameplay-fuga-numero-1.mp4"] == arq.read_bytes()
    assert nuvem.estado()["salvos"] == 1


def test_programa_fechado_no_meio_continua_depois(gh):
    video(1), video(2)
    nuvem.ligar(CHAVE)
    gh.falhar(r"POST .*/assets", "cair", "cair", "cair")
    with pytest.raises((nuvem.ErroGitHub, OSError)):
        nuvem.salvar_tudo()
    assert [a["state"] for a in gh.ativos.values()] == ["starter"]
    nuvem.salvar_tudo()
    assert nuvem.estado()["salvos"] == 2 and len(gh.ativos) == 4 and all(a["state"] == "uploaded" for a in gh.ativos.values())


def test_video_refeito_nao_apaga_o_antigo(gh):
    video(1, dados=b"primeiro")
    nuvem.ligar(CHAVE)
    nuvem.salvar_tudo()
    video(1, dados=b"segundo, refeito")
    nuvem.salvar_tudo()
    assert gh.conteudo["corte-01-gta-6-gameplay-fuga-numero-1.mp4"] == b"primeiro"
    assert gh.conteudo["corte-01-gta-6-gameplay-fuga-numero-1-v2.mp4"] == b"segundo, refeito"
    assert gh.texto("README.md").count("### Corte 1") == 1 and "numero-1-v2.mp4" in gh.texto("README.md")


def test_computador_novo_continua_a_mesma_lista(gh):
    video(1)
    nuvem.ligar(CHAVE)
    nuvem.salvar_tudo()
    import shutil
    shutil.rmtree(config.OUTPUT)
    config.OUTPUT.mkdir()
    video(1, grupo="outra-live_20261223-0900")
    nuvem.ligar(CHAVE)
    nuvem.salvar_tudo()
    assert "2 vídeo(s) salvos" in gh.texto("README.md") and len(gh.lancamentos) == 2
    assert len(json.loads(gh.texto("catalogo.json"))["salvos"]) == 2


def test_repositorio_publico_so_com_a_confirmacao_do_dono(gh):
    video(1)
    gh.privado = False
    for publico in (False, None, "sim", 1):                        # só o True da tela vale
        r = TestClient(server.criar_app()).post("/api/nuvem/ligar", json={"chave": CHAVE, "publico": publico}).json()
        assert r["confirmar_publico"] is True and r["ajustes"] == "https://github.com/dono/Sistema-De-Cortes/settings"
    assert not nuvem.ligada() and not (config.RAIZ / ".env").exists() and not gh.ativos and not gh.tem_ramo
    e = nuvem.ligar(CHAVE, publico=True)
    assert e["ligada"] and e["publico"] and "confirmar_publico" not in e
    nuvem.salvar_tudo()
    assert nuvem.estado()["salvos"] == 1
    nuvem.desligar()                                               # ligar de novo pergunta outra vez
    assert nuvem.ligar(CHAVE)["confirmar_publico"] is True


def test_biblioteca_comeca_num_ramo_so_dela(gh):
    nuvem.ligar(CHAVE)
    assert set(gh.arquivos) == {"README.md", "catalogo.json"} and gh.tem_ramo
    assert nuvem._criar_ramo("dono/Sistema-De-Cortes") is False    # da segunda vez, usa o que já existe


@pytest.mark.parametrize("com_video", [False, True])
def test_chave_nova_que_so_le_e_recusada_na_hora(gh, com_video):
    if com_video:
        video(1)
    nuvem.ligar(CHAVE)
    nuvem.salvar_tudo()
    gh.so_leitura = True                                           # os arquivos já estão iguais lá, mas a gravação é testada assim mesmo
    with pytest.raises(nuvem.ErroGitHub, match="Read and write"):
        nuvem.ligar(CHAVE)


def test_se_virar_publico_depois_para_de_enviar(gh):
    nuvem.ligar(CHAVE)
    video(1)
    gh.privado = False
    with pytest.raises(nuvem.ErroGitHub, match="público"):
        nuvem.salvar_tudo()
    assert not gh.ativos


@pytest.mark.parametrize("prepara, mensagem", [
    (lambda g: setattr(g, "chave", "outra"), "não aceitou a chave"),
    (lambda g: setattr(g, "existe", False), "Não achei o repositório"),
    (lambda g: setattr(g, "so_leitura", True), "Read and write"),
    (lambda g: g.falhar("GET /user", 429), "pediu uma pausa"),
    (lambda g: g.falhar("GET /user", 302), "mudou de nome"),
])
def test_erros_ao_ligar_explicam_o_que_fazer(gh, prepara, mensagem):
    prepara(gh)
    with pytest.raises(nuvem.ErroGitHub, match=mensagem):
        nuvem.ligar(CHAVE)
    assert not nuvem.ligada() and not os.environ.get("GITHUB_BIBLIOTECA")


@pytest.mark.parametrize("ruim", ["", None, "ghp_1234567890123456789012", "github_pat_curta", CHAVE + "\nLLM_PROVIDER=x", CHAVE + " x", "x" * 5000])
def test_chave_estranha_nem_sai_do_computador(gh, ruim):
    with pytest.raises(ValueError):
        nuvem.ligar(ruim)
    assert not gh.pedidos


def test_so_vai_o_que_esta_pronto(gh, monkeypatch):
    video(1)
    video(2, txt=False, idade=5)                                  # ainda está sendo gravado
    video(3, txt=False, idade=7200)                               # vídeo antigo, sem texto: vai
    video(4, grupo="demonstracao-a-ia-edita_20261222-1000")       # demonstração não é vídeo do dono
    monkeypatch.setattr(nuvem, "MAIOR", 200_000)
    video(5, dados=b"x" * 200_001)                                # maior do que o GitHub aceita
    assert sorted(v["corte"] for v in nuvem.videos()) == [1, 3]


def test_pausar_para_o_envio_no_meio(gh, monkeypatch):
    video(1, dados=os.urandom(3_000_000))
    nuvem.ligar(CHAVE)
    ler = nuvem._Leitor.read

    def pausa_no_meio(self, n=-1):
        if self.lido > 500_000:
            nuvem.pausar(True)
        return ler(self, n)

    monkeypatch.setattr(nuvem._Leitor, "read", pausa_no_meio)
    with pytest.raises(nuvem.Pausado):
        nuvem.salvar_tudo()
    assert nuvem.estado()["pausada"] and nuvem.estado()["salvos"] == 0
    monkeypatch.setattr(nuvem._Leitor, "read", ler)
    nuvem.pausar(False)
    nuvem.salvar_tudo()
    assert nuvem.estado()["salvos"] == 1


def test_env_guarda_a_chave_sem_mexer_no_resto(gh):
    env = config.RAIZ / ".env"
    env.write_bytes("# coment\xe1rio antigo\r\nLLM_PROVIDER=none\r\nWHISPER_MODEL=small".encode("latin-1"))
    nuvem.ligar(CHAVE)
    linhas = env.read_bytes().splitlines()
    assert linhas[:3] == ["# coment\xe1rio antigo".encode("latin-1"), b"LLM_PROVIDER=none", b"WHISPER_MODEL=small"]
    assert linhas[3:] == [f"GITHUB_BIBLIOTECA={CHAVE}".encode()]
    if os.name == "posix":
        assert env.stat().st_mode & 0o077 == 0
    nuvem.desligar()
    assert CHAVE.encode() not in env.read_bytes() and b"LLM_PROVIDER=none" in env.read_bytes() and not nuvem.ligada()


def test_chave_nunca_aparece(gh):
    video(1)
    nuvem.ligar(CHAVE)
    nuvem.salvar_tudo()
    assert CHAVE not in json.dumps(nuvem.estado()) and CHAVE not in (config.OUTPUT / ".github.json").read_text(encoding="utf-8")
    assert not any(CHAVE.encode() in d for d in [*gh.arquivos.values(), *gh.conteudo.values()])
    assert all(CHAVE not in rota for rota, _ in gh.pedidos)
    with pytest.raises(ValueError):
        nuvem._pedir("GET", "https://exemplo.com/roubo")
    gh.falhar("GET /user", 302)
    with pytest.raises(nuvem.ErroGitHub):                          # não segue o desvio levando a chave
        nuvem._pedir("GET", "/user")


def test_pagina_nao_deixa_o_titulo_virar_formatacao(gh):
    video(1, titulo="GTA 6: [clique](http://ruim) <img src=x> @alguem **oi** `x` #gta6")
    nuvem.ligar(CHAVE)
    nuvem.salvar_tudo()
    titulo = next(li for li in gh.texto("README.md").splitlines() if li.startswith("### "))
    assert "@" not in titulo and "](" not in titulo.replace("\\]", "") and "\\<img" in titulo and "\\*\\*oi" in titulo


def test_biblioteca_grande(gh, monkeypatch):
    nuvem.ligar(CHAVE)
    salvos = {f"r/Corte {n}/v.mp4": {"bytes": 1, "link": "https://github.com/a/b/c.mp4", "titulo": f"Vídeo {n} " + "texto " * 200, "quando": n, "corte": n}
              for n in range(1200)}
    nuvem._gravar(salvos=salvos)
    nuvem.salvar_tudo()
    assert len(gh.arquivos["catalogo.json"]) > 1_000_000
    assert gh.texto("README.md").count("**[Baixar o vídeo]") == nuvem.NA_PAGINA
    assert len(nuvem._catalogo_do_github("dono/Sistema-De-Cortes")) == 1200


def test_release_cheia_abre_outra(gh, monkeypatch):
    monkeypatch.setattr(nuvem, "POR_LANCAMENTO", 4)
    for n in range(1, 6):
        video(n)
    nuvem.ligar(CHAVE)
    nuvem.salvar_tudo()
    assert list(gh.lancamentos) == [RODADA, f"{RODADA}-parte-2", f"{RODADA}-parte-3"] and nuvem.estado()["salvos"] == 5


def esperar(condicao, prazo=10):
    fim = time.time() + prazo
    while not condicao():
        assert time.time() < fim, nuvem.estado()
        time.sleep(0.02)


def test_em_segundo_plano_e_depois_de_um_erro(gh, monkeypatch):
    monkeypatch.setattr(nuvem, "acordar", ACORDAR)
    monkeypatch.setattr(nuvem, "ESPERA", 0.1)
    assert nuvem.acordar() is False and nuvem._linha is None       # desligado: não faz nada
    video(1)
    gh.falhar(r"GET .*/releases/tags", 503)                        # passa sozinho
    nuvem.ligar(CHAVE)
    esperar(lambda: nuvem.estado()["salvos"] == 1 and nuvem.estado()["fase"] == "parado")
    linha = nuvem._linha
    video(2)
    gh.falhar(r"^GET /repos/dono/Sistema-De-Cortes$", 401)      # chave vencida: espera o dono, sem insistir
    nuvem.acordar()
    esperar(lambda: nuvem.estado()["fase"] == "erro")
    pedidos = len(gh.pedidos)
    time.sleep(0.4)
    assert len(gh.pedidos) == pedidos and "não aceitou a chave" in nuvem.estado()["erro"]
    monkeypatch.setattr(nuvem, "_conferir", lambda *a, **k: 1 / 0)   # nem um erro bobo mata a linha
    nuvem.acordar()
    esperar(lambda: "inesperado" in nuvem.estado()["erro"])
    monkeypatch.setattr(nuvem, "_conferir", CONFERIR)
    nuvem.acordar()
    esperar(lambda: nuvem.estado()["salvos"] == 2 and nuvem.estado()["fase"] == "parado")
    assert nuvem._linha is linha and nuvem.estado()["erro"] == ""
    nuvem.desligar()


def test_rotas_so_deste_computador(gh):
    video(1)
    c = TestClient(server.criar_app())
    assert c.get("/api/nuvem").json()["ligada"] is False
    r = c.post("/api/nuvem/ligar", json={"chave": "errada"})
    assert r.status_code == 400 and "github_pat_" in r.json()["detail"]
    assert c.post("/api/nuvem/ligar", json={"chave": CHAVE}, headers={"Origin": "https://site-ruim.com"}).status_code == 403
    r = c.post("/api/nuvem/ligar", json={"chave": CHAVE})
    assert r.status_code == 200 and r.json()["ligada"] and CHAVE not in r.text
    assert c.post("/api/nuvem/pausar", json={}).json()["pausada"] is True
    assert c.post("/api/nuvem/continuar", json={}).json()["pausada"] is False
    assert c.post("/api/nuvem/salvar", json={}).status_code == 200
    assert c.post("/api/nuvem/apagar-tudo", json={}).status_code == 404
    gh.chave = "vencida"
    r = c.post("/api/nuvem/ligar", json={"chave": CHAVE})
    assert r.status_code == 502 and "não aceitou a chave" in r.json()["detail"]
    assert c.post("/api/nuvem/desligar", json={}).json()["ligada"] is False


def test_sem_internet_a_rota_explica(gh, monkeypatch):
    monkeypatch.setattr(nuvem, "API", "http://127.0.0.1:9")
    r = TestClient(server.criar_app()).post("/api/nuvem/ligar", json={"chave": CHAVE})
    assert r.status_code == 503 and "internet" in r.json()["detail"]
