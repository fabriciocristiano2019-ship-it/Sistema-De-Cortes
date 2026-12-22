"""Bateria do G.R.I.O.T.: internet ruim, resposta maliciosa, textos de 100 cortes, relevância, privacidade e rotas."""
import json
import random
import re
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from backend import biblioteca, config, llm, postagem, tendencias, texto

SUGESTOES = ["gta 6", "gta 6 gameplay", "gta 6 tiroteio no hospital", "gta 6 fuga da policia", "gta 6 fuga de moto", "gta 6 fuga 6 estrelas",
             "gta 6 assalto ao banco", "gta 6 assalto a joalheria", "gta 6 momentos engraçados", "gta 6 corrida de carro", "gta 6 melhores momentos",
             "gta 6 alanzoka", "gta 6 vazamento", "gta 6 savefile download", "gta 6 fuga lucia", "gta 6 mod menu apk", "gta 6 engraçado"]


@pytest.fixture
def ligado(monkeypatch, tmp_path):
    """Pesquisa ligada, com a pasta de dados só do teste e sem modelo de IA."""
    monkeypatch.setenv("TENDENCIAS", "ligado")
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    monkeypatch.setattr(config, "DATA", tmp_path / "data")
    monkeypatch.setattr(tendencias, "_falhou", {})
    monkeypatch.setattr(tendencias, "_rodando", {})
    monkeypatch.setattr(llm, "pedir_json", lambda *a, **k: (_ for _ in ()).throw(llm.LLMIndisponivel("sem modelo")))
    return tmp_path


@pytest.fixture
def internet(ligado, monkeypatch):
    """Internet de mentira: guarda o que foi pedido e responde como o YouTube e o Google."""
    pedidos = []

    def pegar(url, prazo=4, limite=0, cabecalhos=None):
        pedidos.append((url, cabecalhos or {}))
        assert tendencias._permitido(url)
        if "suggestqueries" in url:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["q"][0]
            return json.dumps([q, SUGESTOES, []]).encode()
        if "trends.google" in url:
            return "<rss><channel><item><title>gta 6 data</title></item><item><title>programação globo</title></item></channel></rss>".encode()
        raise OSError("fora do ar")

    monkeypatch.setattr(tendencias, "_pegar", pegar)
    return pedidos


def _tl(fala):
    return {"projeto": {"nome": "x"}, "cortes": [], "transcricao": {"palavras": [
        {"p": p, "i": round(k * 0.3, 2), "f": round(k * 0.3 + 0.2, 2)} for k, p in enumerate(fala.split())]}}


# --------------------------------------------------------------------------- #
# Internet ruim: nunca trava, nunca quebra, sempre entrega texto
# --------------------------------------------------------------------------- #
class _Ruim(BaseHTTPRequestHandler):
    def do_GET(self):
        caso = self.path.split("/")[1].split("?")[0]
        if caso.isdigit():
            self.send_response(int(caso)); self.end_headers(); return
        if caso == "desvio":
            self.send_response(302); self.send_header("Location", "http://localhost:9/fora"); self.end_headers(); return
        self.send_response(200); self.end_headers()
        try:
            if caso == "gigante":
                for _ in range(400):
                    self.wfile.write(b"x" * 65536)
            elif caso == "pingando":
                for _ in range(200):
                    self.wfile.write(b"x"); self.wfile.flush(); time.sleep(0.05)
            else:
                self.wfile.write(b"ok")
        except OSError:
            pass

    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def site_ruim():
    s = ThreadingHTTPServer(("127.0.0.1", 0), _Ruim)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


@pytest.mark.parametrize("caso", ["403", "429", "500", "gigante", "pingando", "desvio"])
def test_pedido_com_problema_para_logo_e_vira_erro_tratado(site_ruim, monkeypatch, caso):
    monkeypatch.setattr(tendencias, "_permitido", lambda url: url.startswith("http://127.0.0.1:"))
    t = time.time()
    with pytest.raises((OSError, ValueError)):
        tendencias._pegar(f"{site_ruim}/{caso}", prazo=0.6)
    assert time.time() - t < 2.5


@pytest.mark.parametrize("resposta", [b"", b"{quebrado", b"[]", b"null", b'["x"]', b'["x", {"a": 1}]', b'["x", [1, null, {"a": 2}]]', b"\xff\xfe\x00lixo",
                                      b"<html>captcha</html>"])
def test_resposta_quebrada_nao_derruba_a_pesquisa(ligado, monkeypatch, resposta):
    monkeypatch.setattr(tendencias, "_pegar", lambda *a, **k: resposta)
    p = tendencias.pesquisar("GTA 6")
    assert p["buscas"] == [] and p["aviso"]
    i = tendencias.ideias(p)
    assert len(i["titulos"]) == len(postagem.SITUACOES) and all(i["hashtags"].values())      # a janela nunca fica vazia


def test_site_que_nao_responde_nao_segura_a_pesquisa_nem_o_corte(ligado, monkeypatch):
    solta = threading.Event()
    monkeypatch.setattr(tendencias, "sugestoes", lambda p: solta.wait(20) and [])
    monkeypatch.setattr(tendencias, "em_alta", lambda: solta.wait(20) and [])
    monkeypatch.setattr(tendencias, "PRAZO", 0.8)
    try:
        t = time.time()
        p = tendencias.pesquisar("GTA 6")
        assert time.time() - t < 2 and p["buscas"] == []
        t = time.time()
        monkeypatch.setattr(tendencias, "_falhou", {})
        monkeypatch.setattr(tendencias, "PRAZO", 15)
        assert tendencias.para_o_corte({}, "GTA 6", esperar=0.5) is None
        assert time.time() - t < 1.5
    finally:
        solta.set()


def test_sem_internet_usa_a_ultima_pesquisa_e_nao_insiste(internet, monkeypatch):
    p = tendencias.pesquisar("GTA 6")
    assert p["nova"] and p["buscas"]
    arq = tendencias._arquivo("GTA 6")
    velha = json.loads(arq.read_text(encoding="utf-8"))
    velha["quando"] -= 3 * 86400
    arq.write_text(json.dumps(velha), encoding="utf-8")
    vezes = []
    monkeypatch.setattr(tendencias, "_pegar", lambda *a, **k: vezes.append(1) or (_ for _ in ()).throw(OSError("sem rede")))
    de_novo = tendencias.pesquisar("GTA 6")
    assert [b["chave"] for b in de_novo["buscas"]] == [b["chave"] for b in p["buscas"]] and "última pesquisa" in de_novo["aviso"]
    n = len(vezes)
    for _ in range(5):                                                            # 5 cortes seguidos: não tenta 5 vezes
        assert tendencias.para_o_corte({}, "GTA 6", esperar=0.5)["buscas"]
    assert len(vezes) == n


@pytest.mark.parametrize("conteudo", ["{estragado", "[]", "null", '{"buscas": 3, "quando": 1}', '{"buscas": [1, {"tema": 2}], "quando": 1}',
                                      '{"buscas": [], "quando": "ontem"}'])
def test_pesquisa_guardada_estragada_nao_trava(internet, conteudo):
    arq = tendencias._arquivo("GTA 6")
    arq.parent.mkdir(parents=True)
    arq.write_text(conteudo, encoding="utf-8")
    assert tendencias.pesquisar("GTA 6")["buscas"]


def test_pesquisa_uma_vez_por_jogo_mesmo_com_varios_pedidos_juntos(internet):
    for _ in range(6):
        tendencias.comecar({"jogo": "GTA 6"})
    assert tendencias.para_o_corte({}, "GTA 6")["buscas"]
    antes = len(internet)
    assert antes == len(tendencias.PERGUNTAS) + 1 <= 12
    tendencias.pesquisar("GTA 6")
    assert len(internet) == antes                                                 # guardada por 12 horas


# --------------------------------------------------------------------------- #
# Segurança e privacidade
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("url", ["http://www.youtube.com/x", "https://exemplo.com/", "https://www.youtube.com.exemplo.com/", "file:///etc/passwd",
                                 "https://www.youtube.com:8443/", "https://eu:senha@www.youtube.com/", "https://127.0.0.1/", "ftp://www.youtube.com/"])
def test_so_acessa_enderecos_da_lista(url):
    with pytest.raises(ValueError):
        tendencias._pegar(url)


def test_xml_com_entidades_e_recusado():
    bomba = b'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "xxxxxxxx">]><rss><channel><item><title>&x;</title></item></channel></rss>'
    with pytest.raises(ValueError):
        tendencias._xml(bomba)


def test_nada_pessoal_sai_do_computador(internet):
    projeto = {"nome": "live do fulano 12-12 cpf 123", "entrada": r"C:\\Users\\Fulano\\Videos\\gta 6 minha live secreta.mp4", "n_corte": 1}
    assert tendencias.comecar(projeto) == "GTA 6"
    tendencias.para_o_corte(projeto, "GTA 6")
    tudo = urllib.parse.unquote_plus(" ".join(u + str(c) for u, c in internet)).lower()
    assert len(internet) >= 5
    for proibido in ("fulano", "secreta", "users", "cpf", "live do", ".mp4"):
        assert proibido not in tudo
    for url, _ in internet:
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("q")
        assert not q or re.fullmatch(r"GTA 6( [\wçã ]+)?", q[0])


def test_o_pedido_se_apresenta_de_um_jeito_generico(monkeypatch, site_ruim):
    visto = {}

    class Abridor:
        def open(self, pedido, timeout=None):
            visto.update(pedido.header_items())
            raise OSError("parou aqui")

    monkeypatch.setattr(tendencias.urllib.request, "build_opener", lambda *a: Abridor())
    with pytest.raises(OSError):
        tendencias._pegar("https://www.youtube.com/x")
    assert visto == {"User-agent": "Mozilla/5.0", "Accept-language": "pt-BR"}


def test_desligada_ou_na_demonstracao_nao_usa_a_internet(internet, monkeypatch):
    for projeto in ({"jogo": "GTA 6", "tendencias": False}, {"jogo": "GTA 6", "demo": True}, {"nome": "video sem jogo"}):
        assert tendencias.comecar(projeto) is None
        assert tendencias.para_o_corte(projeto, projeto.get("jogo")) is None
    monkeypatch.setenv("TENDENCIAS", "desligado")
    assert tendencias.comecar({"jogo": "GTA 6"}) is None and internet == []


# --------------------------------------------------------------------------- #
# O que vira texto
# --------------------------------------------------------------------------- #
def test_buscas_ruins_nunca_viram_titulo(internet):
    p = tendencias.pesquisar("GTA 6")
    chaves = [b["chave"] for b in p["buscas"]]
    assert {"tiroteio no hospital", "fuga da policia", "fuga de moto", "fuga 6 estrelas", "assalto ao banco"} <= set(chaves)
    assert "engracado" not in chaves                                             # sozinho não é frase
    tudo = json.dumps(p, ensure_ascii=False).lower()
    for ruim in ("alanzoka", "vazamento", "savefile", "apk"):
        assert ruim not in tudo
    assert not any("lucia" in c for c in chaves)                                 # nome de pessoa: no máximo dá ideia
    temas = {b["chave"]: b["tema"] for b in p["buscas"]}
    assert temas["fuga da policia"] == "fuga da polícia" and temas["assalto a joalheria"] == "assalto à joalheria"
    assert p["alta"] == ["gta 6 data"]                                           # programação da TV não interessa


@pytest.mark.parametrize("busca", ["gta 6 <script>alert(1)</script>", "gta 6 porra", "gta 6 " + "fuga " * 60, "gta 6 fuga\u202egpj.exe",
                                   "gta 6 fuga do fulano de tal", "gta 6 tiroteio na escola do bairro x", "gta 6 dinheiro infinito", "", "   ",
                                   "outro jogo fuga", "gta 6 clutch meme", "gta 6 fuga de", "gta 6 7 estrelas"])
def test_sugestao_maliciosa_ou_sem_sentido_nao_passa(busca):
    buscas, _ = tendencias.organizar("GTA 6", [("", [busca])])
    assert buscas == []


def test_so_entra_no_corte_a_busca_que_combina(internet):
    p = tendencias.pesquisar("GTA 6")

    def temas(fala):
        return [b["chave"] for b in postagem.temas_do_corte(p, fala, postagem.qual_situacao(fala))]

    assert temas("a polícia tá vindo corre pega a moto") [0] in ("fuga de moto", "fuga da policia")
    assert "fuga de moto" not in temas("a polícia tá vindo corre") and "fuga da policia" in temas("a polícia tá vindo corre")
    assert "fuga 6 estrelas" in temas("seis estrelas a polícia veio") and "fuga 6 estrelas" not in temas("cinco estrelas a polícia veio")
    assert "tiroteio no hospital" in temas("atira tem gente no hospital") and "tiroteio no hospital" not in temas("atira atira")
    assert "assalto ao banco" in temas("vamos fazer o assalto ao banco") and temas("cadê o dinheiro") == []
    assert temas("bom dia galera tudo bem") == []


FALAS = ["A polícia tá vindo olha a viatura pega a moto corre", "atira atira granada explodiu tudo", "que porra é essa caralho morreu",
         "vamos fazer o assalto ao banco agora o dinheiro tá aqui", "kkkkk não aguento de rir", "acelera o carro bateu", "mano olha isso",
         "quem faria isso?", "", "consegui matei os dois ganhei", "bom agora vou guardar as coisas na garagem", "seis estrelas polícia fugi"]


@pytest.mark.parametrize("com_pesquisa", [True, False])
@pytest.mark.parametrize("jogo", ["GTA 6", "Minecraft", "Call of Duty Modern Warfare III Campanha", None])
def test_cem_cortes_seguidos(internet, com_pesquisa, jogo):
    pesquisa = tendencias.pesquisar("GTA 6") if com_pesquisa else None
    if pesquisa and jogo != "GTA 6":
        pesquisa = {**pesquisa, "jogo": jogo}
    rnd, usados, ganchos = random.Random(7), set(), set()
    for k in range(1, 101):
        fala = rnd.choice(FALAS)
        post = postagem.gerar(_tl(fala), {"jogo": jogo, "n_corte": k, "acao": {"mapa": [rnd.random()] * 5}}, pesquisa, usados)
        titulo = post["titulo"]
        chave = postagem.chave_do_titulo(titulo)
        assert chave not in usados, titulo                                       # nenhum título repetido
        usados.add(chave)
        ganchos.add(post["gancho"])
        assert len(titulo) <= 100
        if jogo:
            assert titulo.startswith(f"{jogo.upper()} GAMEPLAY: ")
        for rede in ("instagram", "youtube", "tiktok"):
            t = post[rede]
            tags = re.findall(r"#\w+", t)
            assert len(t) <= 100 and 4 <= len(tags) <= 5 and len(set(tags)) == len(tags), t
            assert not postagem.tem_palavrao(t) and "…" not in "".join(tags)
        assert not postagem.tem_palavrao(titulo) and "#shorts" in post["youtube"] and "#fyp" in post["tiktok"]
        # a hashtag do momento combina com o que foi falado
        ditas = postagem._palavras(fala)
        if "#fugademoto" in post["hashtags"]:
            assert "moto" in ditas
        if "#assaltoaobanco" in post["hashtags"]:
            assert "banco" in ditas
        if "#policia" in post["hashtags"]:
            assert ditas & postagem.SITUACOES["fuga"]["chaves"]
    assert len(ganchos) >= 95


def test_cem_cortes_iguais_nao_repetem_titulo():
    usados = set()
    for k in range(1, 101):
        post = postagem.gerar(_tl("atira atira que tiroteio"), {"jogo": "GTA 6", "n_corte": k}, None, usados)
        assert postagem.chave_do_titulo(post["titulo"]) not in usados and len(post["titulo"]) <= 100
        usados.add(postagem.chave_do_titulo(post["titulo"]))


def test_todo_gancho_local_e_limpo_curto_e_combina():
    for nome, s in postagem.SITUACOES.items():
        assert len(set(s["ganchos"])) == len(s["ganchos"]) >= 12
        for g in s["ganchos"]:
            assert not postagem.tem_palavrao(g) and len(g) <= 48 and g == g.upper(), g
            assert ":" not in g
    for m in postagem.MODELOS_DO_TEMA + postagem.MODELOS_PLURAL:
        assert len(postagem.montar_titulo("GTA 6", m.format(t="X" * 28, e="🔥"))) <= 100


def test_palavra_comum_so_decide_quando_nao_tem_outra():
    assert postagem.qual_situacao("mano meu olha nossa caramba a polícia") == "fuga"
    assert postagem.qual_situacao("mano olha isso") == "reacao"
    assert postagem.qual_situacao("mano olha isso", agitado=True) == "agito"
    assert postagem.qual_situacao("bom dia") == "geral"


@pytest.mark.parametrize("fala, agitado, certa", [
    ("olha quanto dinheiro tem aqui", True, "dinheiro"),                         # falar em dinheiro não é assalto
    ("senta no banco aí", True, "agito"),
    ("vamos roubar o cofre pega o dinheiro é um milhão", False, "assalto"),
    ("agora vou guardar o carro na garagem", False, "geral"),                    # carro parado não é corrida
    ("acelera o carro bateu", False, "corrida"),
    ("vou comprar uma arma", False, "geral"),                                    # loja de armas não é tiroteio
    ("pega a arma", True, "tiro"),
])
def test_o_gancho_nao_promete_o_que_nao_tem_no_corte(fala, agitado, certa):
    assert postagem.qual_situacao(fala, agitado) == certa
    for k in range(1, 30):
        t = postagem.gerar(_tl(fala), {"jogo": "GTA 6", "n_corte": k, "acao": {"mapa": [0.9 if agitado else 0.1] * 5}})
        if certa != "assalto":
            assert "ASSALTO" not in t["titulo"] and "#assalto" not in t["texto"]


def test_titulo_nao_repete_o_que_ja_esta_na_biblioteca(ligado, monkeypatch):
    monkeypatch.setattr(config, "RAIZ", ligado)
    monkeypatch.setattr(config, "OUTPUT", ligado / "output")
    primeiro = postagem.gerar(_tl("a polícia tá vindo"), {"jogo": "GTA 6", "n_corte": 1})
    pasta = ligado / "output" / "live_20261222-1000" / "Corte 01"
    pasta.mkdir(parents=True)
    (pasta / "v.mp4").write_bytes(b"0")
    postagem.salvar(primeiro, pasta / "v.mp4")
    assert len(biblioteca.listar()) == 1
    segundo = postagem.gerar(_tl("a polícia tá vindo"), {"jogo": "GTA 6", "n_corte": 1}, None, postagem.titulos_usados())
    assert postagem.chave_do_titulo(segundo["titulo"]) != postagem.chave_do_titulo(primeiro["titulo"])


def test_modelo_de_ia_que_repete_titulo_ou_xinga_cai_nas_regras_locais(ligado, monkeypatch):
    monkeypatch.setattr(llm, "pedir_json", lambda *a, **k: {"gancho": "Fuga Insana 🚓", "descricao": "Olha essa fuga", "hashtags": ["#fuga"]})
    a = postagem.gerar(_tl("polícia"), {"jogo": "GTA 6"})
    assert "FUGA INSANA" in a["titulo"]
    b = postagem.gerar(_tl("polícia"), {"jogo": "GTA 6"}, None, {postagem.chave_do_titulo(a["titulo"])})
    assert b["titulo"] != a["titulo"] and "repetiu" in b["origem"]


# --------------------------------------------------------------------------- #
# Canal e chave do YouTube
# --------------------------------------------------------------------------- #
UC = "UC" + "a" * 22


def _feed(videos):
    corpo = "".join(f'<entry><yt:videoId>{i}</yt:videoId><title>{t}</title><published>{d}</published><media:group><media:community>'
                    f'<media:statistics views="{v}"/></media:community></media:group></entry>' for i, t, d, v in videos)
    return (f'<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/" '
            f'xmlns="http://www.w3.org/2005/Atom"><title>Canal</title><author><name>Canal de Teste</name></author>{corpo}</feed>').encode()


@pytest.mark.parametrize("link", [UC, f"https://www.youtube.com/channel/{UC}", f"youtube.com/channel/{UC}/shorts", "https://www.youtube.com/@canal.teste",
                                  "@canal.teste", "https://m.youtube.com/@canal.teste/videos", "https://www.youtube.com/c/CanalTeste"])
def test_aceita_os_jeitos_de_escrever_o_canal(monkeypatch, link):
    monkeypatch.setattr(tendencias, "_pegar", lambda url, **k: f'<link rel="canonical" href="https://www.youtube.com/channel/{UC}">'.encode())
    assert tendencias.id_do_canal(link) == UC


@pytest.mark.parametrize("link", ["", "https://exemplo.com/@x", "javascript:alert(1)", "https://www.youtube.com/watch?v=abc", "file:///etc", "@a b"])
def test_link_que_nao_e_de_canal_explica(link):
    with pytest.raises(ValueError, match="link do canal"):
        tendencias.id_do_canal(link)


def test_canal_mostra_o_que_rendeu_e_avisa_da_restricao(ligado, monkeypatch):
    dia = time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() - 10 * 86400))
    videos = [(f"{k:011d}", "Fuga da polícia" if k < 4 else "Outro", dia, 5000 if k < 4 else 3) for k in range(12)]
    vistos = []

    def pegar(url, prazo=4, limite=0, cabecalhos=None):
        vistos.append((url, cabecalhos))
        if "feeds" in url:
            return _feed(videos)
        return json.dumps({"items": [{"id": f"{k:011d}", "contentDetails": {"contentRating": {"ytRating": "ytAgeRestricted"} if k > 5 else {}}}
                                     for k in range(12)]}).encode()

    monkeypatch.setattr(tendencias, "_pegar", pegar)
    c = tendencias.canal(UC)
    assert c["nome"] == "Canal de Teste" and c["videos"][0]["por_dia"] == pytest.approx(500, rel=0.02) and len(c["videos"]) == 12
    assert any("Restrição de idade" in f for f in c["leitura"]) and any("fuga da polícia" in f for f in c["leitura"])
    monkeypatch.setenv("YOUTUBE_API_KEY", "chave-secreta")
    c = tendencias.canal(UC)
    assert sum(v["restrito"] for v in c["videos"]) == 6 and "6 de 12" in c["leitura"][0]
    assert not any("chave-secreta" in u for u, _ in vistos)                      # a chave nunca vai no endereço
    assert all("googleapis.com" in u for u, h in vistos if h)


def test_mais_vistos_com_a_chave(ligado, monkeypatch):
    def pegar(url, prazo=4, limite=0, cabecalhos=None):
        if "/search" in url:
            return json.dumps({"items": [{"id": {"videoId": f"{k:011d}"}} for k in range(3)] + [{"id": {"videoId": "../../x"}}]}).encode()
        return json.dumps({"items": [{"id": f"{k:011d}", "snippet": {"title": ["Fuga #gta6", "porra #gta6", "Gta 6 download apk"][k], "description": ""},
                                      "statistics": {"viewCount": str(k * 10 + 5)}} for k in range(3)]}).encode()

    monkeypatch.setattr(tendencias, "_pegar", pegar)
    v = tendencias.mais_vistos("GTA 6", "k")
    assert [x["titulo"] for x in v] == ["Fuga #gta6"] and v[0]["hashtags"] == ["#gta6"] and v[0]["url"].startswith("https://www.youtube.com/shorts/")


# --------------------------------------------------------------------------- #
# Rotas
# --------------------------------------------------------------------------- #
@pytest.fixture
def cliente():
    from fastapi.testclient import TestClient

    from backend.server import criar_app
    from backend.sessao import SESSAO
    SESSAO.projeto = SESSAO.projeto or {"nome": "live gta 6", "entrada": "input/video.mp4"}
    return TestClient(criar_app())


def test_rotas(internet, cliente):
    r = cliente.get("/api/tendencias", params={"jogo": "GTA 6"}).json()
    assert r["ideias"] is None and "GTA 6" in r["jogos"] and internet == []      # abrir a janela não usa a internet sozinho
    r = cliente.post("/api/tendencias/pesquisar", json={"jogo": "GTA 6"})
    assert r.status_code == 200
    i = r.json()["ideias"]
    assert len(i["temas"]) >= 5 and all(t["titulo"].startswith("GTA 6 GAMEPLAY: ") for t in i["temas"])
    assert len({t["titulo"] for t in i["temas"] + i["titulos"]}) == len(i["temas"]) + len(i["titulos"])
    assert all(4 <= v.count("#") <= 5 for v in i["hashtags"].values())
    assert cliente.get("/api/tendencias", params={"jogo": "GTA 6"}).json()["ideias"]["temas"]
    for ruim in ({}, {"jogo": ""}, {"jogo": "porra"}, {"jogo": ["x"] * 0}, {"jogo": "<>"}):
        assert cliente.post("/api/tendencias/pesquisar", json=ruim).status_code == 400
    assert cliente.post("/api/tendencias/canal", json={"link": "https://exemplo.com"}).status_code == 400


def test_rotas_so_neste_computador(internet, cliente):
    for metodo, rota in (("get", "/api/tendencias"), ("post", "/api/tendencias/pesquisar"), ("post", "/api/tendencias/canal")):
        assert getattr(cliente, metodo)(rota, headers={"Host": "site-malicioso.com"}).status_code == 403
        r = getattr(cliente, metodo)(rota, headers={"Origin": "https://site-malicioso.com"})
        assert "access-control-allow-origin" not in r.headers                    # outro site não consegue ler
        assert r.status_code == 403 or metodo == "get"                           # nem mandar pesquisar
    assert internet == []


def test_nome_de_jogo_estranho_nao_sai_da_pasta(internet):
    for nome in ("../../etc/passwd", "con", "a/b\\c", "jogo\x00x", "🎮🎮"):
        jogo = tendencias.limpar_jogo(nome)
        if jogo:
            assert tendencias._arquivo(jogo).parent == config.DATA / "_tendencias"
        tendencias.pesquisar(nome)
    assert texto.normalizar(tendencias.limpar_jogo("GTA 6!")) == "gta 6"
