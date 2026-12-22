"""G.R.I.O.T. pesquisa o que o pessoal está procurando sobre o jogo e transforma em texto para postar.

G.R.I.O.T. é a IA da Shuri. Ela trabalha ao lado dos outros agentes, sem nunca segurar um corte:

* **Onde pesquisa (de graça, sem chave):** sugestões de busca do YouTube no Brasil, que são o que as pessoas
  digitam de verdade, o Google Trends Brasil (só o que for de jogo) e o feed público de um canal.
* **Opcional:** com a chave grátis do YouTube no .env (YOUTUBE_API_KEY), mostra também os Shorts mais vistos do
  jogo na semana e quais vídeos do canal estão com restrição de idade.
* **O que usa sozinha no corte:** só uma busca feita de palavras conhecidas (``VOCABULARIO``) e que tem a ver com o
  que acontece ali. Nome de pessoa, outro criador, vazamento e pirataria nunca vão para o texto. O YouTube pode
  remover vídeo com hashtag enganosa: https://support.google.com/youtube/answer/6390658?hl=pt-BR
* **Privacidade:** só o nome do jogo e o tema saem do computador, para os endereços de ``ENDERECOS``.
* **Sem internet:** vale a última pesquisa guardada, ou as regras locais de ``postagem.py``.

Desligar: Configurações > Edição, ou TENDENCIAS=desligado no .env.
"""
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone

from . import config, postagem, texto, timeline
from .censura import tem_palavrao

AGENTE = "griot"
ENDERECOS = {"suggestqueries.google.com", "trends.google.com", "www.youtube.com", "www.googleapis.com"}
VALE = 12 * 3600               # uma pesquisa por jogo a cada 12 horas
PRAZO = 8.0                    # segundos para a pesquisa inteira
PRAZO_PEDIDO = 4.0             # e para cada pedido
TAMANHO_MAX = 1_000_000        # bytes por resposta
DESCANSO = 600                 # sem internet: só tenta de novo depois de 10 minutos
PERGUNTAS = ("", "gameplay", "shorts", "melhores momentos", "tiroteio", "fuga", "assalto", "corrida", "engraçado", "clutch")

# Palavras que podem ir para título e hashtag, com o acento certo. Quem não está aqui (nome de pessoa, marca, placa de
# vídeo) no máximo aparece na lista de buscas, para dar ideia.
VOCABULARIO = {texto.normalizar(p): p for p in """
tiroteio tiro tiros bala sniper explosão bomba granada arma armas guerra batalha confronto invasão gangue boss chefe ataque emboscada
fuga polícia policial policiais estrela estrelas perseguição viatura helicóptero prisão procurado delegacia
assalto banco joalheria loja lojas roubo dinheiro cofre cassino mercado posto carro-forte milhão milhões
carro carros moto motos corrida corridas drift manobra manobras acidente batida barco avião caminhão velocidade rampa
engraçado engraçados engraçada engraçadas risada risadas zoeira fail trolagem bug bugs susto sustos meme memes
clutch vitória jogada jogadas headshot booyah solo squad duo ranqueada final finais recorde
melhores momentos épico épicos épica insano insana insanos missão missões hospital cidade praia ponte casa mansão ilha deserto
floresta boate boliche aeroporto porto trem metrô zumbi zumbis terror sobrevivência construção construções castelo dragão
favela rua cavalo ouro lama túnel estádio escola shopping elevador telhado submarino tanque quartel navio drone forte
""".split()}
# Uma busca só vira título se for "coisa" + "de onde ou de quê": começa por uma destas palavras
NUCLEOS = {"tiroteio", "batalha", "guerra", "confronto", "invasao", "emboscada", "ataque", "explosao", "fuga", "perseguicao", "assalto", "roubo",
           "corrida", "manobra", "acidente", "missao", "clutch", "sobrevivencia"}
NUCLEOS_PLURAL = {"momentos", "bugs", "sustos", "missoes", "manobras", "construcoes", "corridas", "jogadas", "memes"}
ADJETIVOS = {"engracado", "engracados", "engracada", "engracadas", "epico", "epicos", "epica", "insano", "insana", "insanos", "forte"}
SEM_CONTEUDO = {"de", "da", "do", "das", "dos", "a", "o", "os", "as", "ao", "na", "no", "nas", "nos", "em", "com", "e", "um", "uma",
                "por", "pra", "para", "sem", "ate"}
GENERICAS = {"melhores", "momentos", "epico", "epicos", "epica", "insano", "insana", "insanos", "jogada", "jogadas", "final", "finais"}
FEMININAS = {"loja", "joalheria", "casa", "mansao", "boate", "delegacia"}      # "assalto a loja" -> "assalto à loja"

# Nada de pirataria, vazamento ou trapaça, nem para dar ideia
PROIBIDO = re.compile(r"vazad|vazament|leak|save ?file|\bsaves?\b|\bapk\b|\bmods?\b|modded|menu|hack|cheat|crack|pirat|download|baixar|"
                      r"torrent|gratis|\bv7a\b|\bxit|painel|emulador|infinit|codigo|\bcontas?\b|\bsexo|porn|\bnud|pelad|\b18\b|estupr|suicid")
# Outros criadores e termos que só fazem barulho: nem aparecem na lista
CRIADORES = re.compile(r"\b(alanzoka|alan|bistecone|davy ?jones|coringa|paulinho|cellbit|gaules|nobru|casimiro|\bcaze|felps|jazzghost|"
                       r"authentic|piuzinho|cerol|loud|streamers?|youtuber|raul|rafael|gameplayrj|brksedu|zangado|patife|pewdiepie|mrbeast|"
                       r"ishowspeed|speed|flakes|balakina|rato|resende|robin hood|baiano|mount|apelapato|orochi)\b")
RUIDO = re.compile(r"\b(no commentary|funny|edits?|music|song|trailer|video|videos|animation|channel|moments?|shots?|xbox|series|ps[345]|"
                   r"playstation|switch|rtx|rx|gtx|pc fraco|mobile|celular|minecraft minecraft|not|ultra|4k|60fps|fps|20\d\d)\b")


def ligada(projeto=None):
    """True se pode usar a internet: desligada na demonstração, em Configurações ou no .env."""
    projeto = projeto or {}
    return bool(projeto.get("tendencias", True)) and not projeto.get("demo") \
        and config.env("TENDENCIAS", "ligado").lower() not in ("desligado", "nao", "não", "0", "false")


def limpar_jogo(nome):
    """O nome do jogo pronto para pesquisar: só letras, números e pontuação simples, até 40 caracteres."""
    nome = re.sub(r"[^\w\s:&'.\-!+]", " ", str(nome or ""))
    return re.sub(r"\s+", " ", nome).strip()[:40]


# --------------------------------------------------------------------------- #
# Internet
# --------------------------------------------------------------------------- #
def _permitido(url):
    u = urllib.parse.urlsplit(url)
    return u.scheme == "https" and u.hostname in ENDERECOS and u.port in (None, 443) and not u.username and not u.password


class _SemDesvio(urllib.request.HTTPRedirectHandler):
    """Só segue um redirecionamento para outro endereço da lista."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _permitido(newurl):
            raise urllib.error.URLError("redirecionou para um endereço fora da lista")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _pegar(url, prazo=PRAZO_PEDIDO, limite=TAMANHO_MAX, cabecalhos=None):
    """Os bytes de um endereço da lista. Tem prazo e tamanho máximos; não manda nada que identifique o usuário."""
    if not _permitido(url):
        raise ValueError("Endereço fora da lista permitida.")
    fim = time.monotonic() + prazo
    pedido = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "pt-BR", **(cabecalhos or {})})
    with urllib.request.build_opener(_SemDesvio).open(pedido, timeout=prazo) as r:
        dados = bytearray()
        while True:
            if time.monotonic() > fim:
                raise TimeoutError("demorou demais")
            parte = r.read1(65536) if hasattr(r, "read1") else r.read(65536)
            if not parte:
                return bytes(dados)
            dados += parte
            if len(dados) > limite:
                raise ValueError("resposta grande demais")


def _json(dados):
    return json.loads(dados.decode("utf-8", "replace"))


def _xml(dados):
    """Lê um XML de fora recusando DTD e entidades (o truque de encher a memória com um arquivo pequeno)."""
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)", dados, re.I):
        raise ValueError("XML com definições não é aceito.")
    return ET.fromstring(dados)


def sugestoes(pergunta):
    """O que o YouTube completa quando alguém digita isso no Brasil."""
    q = urllib.parse.urlencode({"client": "firefox", "ds": "yt", "hl": "pt-BR", "gl": "BR", "q": pergunta})
    r = _json(_pegar(f"https://suggestqueries.google.com/complete/search?{q}"))
    lista = r[1] if isinstance(r, list) and len(r) > 1 and isinstance(r[1], list) else []
    return [s[:80] for s in lista if isinstance(s, str)][:15]


def em_alta():
    """Assuntos do Google Trends Brasil neste momento."""
    raiz = _xml(_pegar("https://trends.google.com/trending/rss?geo=BR"))
    return [(i.findtext("title") or "")[:80] for i in raiz.iter("item")][:40]


# --------------------------------------------------------------------------- #
# Das buscas aos temas
# --------------------------------------------------------------------------- #
def tirar_jogo(busca, jogo):
    """'gta 6 fuga de moto' -> 'fuga de moto' (sem acento), ou None se a busca não é desse jogo."""
    n = f" {texto.normalizar(busca)} "
    padrao = next((p for nome, _, p in postagem.JOGOS if texto.normalizar(nome) == texto.normalizar(jogo)), None)
    novo = n.replace(f" {texto.normalizar(jogo)} ", " ")
    if novo == n and padrao:
        novo = re.sub(padrao, " ", n)
    if novo == n:
        return None
    novo = re.sub(r"^ *\d\d ", " ", novo)                     # "ea fc 26 modo carreira": o ano faz parte do nome
    return re.sub(r"\s+", " ", re.sub(r"\b(gameplay|shorts?|br|brasil|ao vivo|agora|live)\b", " ", novo)).strip()


def _proibida(n):
    return bool(PROIBIDO.search(n)) or tem_palavrao(n)


def escrever(tema):
    """O tema com acentos: 'fuga da policia' -> 'fuga da polícia'."""
    ps = tema.split()
    out = []
    for k, p in enumerate(ps):
        if p == "a" and k and k + 1 < len(ps) and ps[k + 1] in FEMININAS and ps[k - 1] in ("assalto", "roubo", "ataque"):
            out.append("à")
        else:
            out.append(VOCABULARIO.get(p, p))
    return " ".join(out)


def usavel(tema):
    """True se o tema pode ir para título e hashtag: curto, só com palavra conhecida e que faz sentido como frase.

    "fuga de moto", "fuga 6 estrelas" e "momentos engraçados" servem; "engraçado", "clutch meme" e nome de pessoa não.
    """
    ps = tema.split()
    if not ps or len(tema) > 28:
        return False
    if ps[:2] == ["melhores", "momentos"]:
        ps = ps[1:]
    if ps[0] not in NUCLEOS and ps[0] not in NUCLEOS_PLURAL:
        return False
    k = 1
    while k < len(ps):
        prox = ps[k + 1] if k + 1 < len(ps) else ""
        if ps[k] in ADJETIVOS:
            k += 1
        elif ps[k] in SEM_CONTEUDO and prox in VOCABULARIO and prox not in ADJETIVOS:
            k += 2
        elif re.fullmatch(r"[2-6]", ps[k]) and prox == "estrelas":
            k += 2
        else:
            return False
    return True


def organizar(jogo, respostas):
    """({buscas usáveis}, [outras buscas]) a partir de [(pergunta, [sugestões])], das mais procuradas para as menos."""
    pontos, outras = {}, {}
    for pergunta, lista in respostas:
        for pos, busca in enumerate(lista):
            tema = tirar_jogo(busca, jogo)
            if not tema or _proibida(tema) or CRIADORES.search(tema):
                continue
            nota = 12 - pos + (4 if pergunta == "" else 0)
            alvo = pontos if usavel(tema) else outras
            # o resto só dá ideia, e só das perguntas gerais: "<jogo> melhores momentos fulano" quase sempre é nome de criador
            if alvo is outras and (pergunta not in ("", "gameplay") or RUIDO.search(tema) or not 3 <= len(tema) <= 40 or tema.isdigit()):
                continue
            alvo[tema] = alvo.get(tema, 0) + nota
    ordem = sorted(pontos, key=lambda t: -pontos[t])
    buscas = [{"tema": escrever(t), "chave": t, "situacao": postagem.situacao_do_tema(t), "pontos": pontos[t]} for t in ordem]
    return buscas[:30], sorted(outras, key=lambda t: -outras[t])[:12]


# --------------------------------------------------------------------------- #
# Pesquisa
# --------------------------------------------------------------------------- #
_trava = threading.Lock()
_rodando, _falhou = {}, {}


def _arquivo(jogo):
    return config.DATA / "_tendencias" / f"{timeline.slug(jogo)}.json"


def guardada(jogo):
    """A última pesquisa desse jogo, ou None."""
    p = timeline.ler_json(_arquivo(jogo), None)
    if not isinstance(p, dict) or not isinstance(p.get("buscas"), list) or not isinstance(p.get("quando"), (int, float)):
        return None
    certas = [b for b in p["buscas"] if isinstance(b, dict) and all(isinstance(b.get(k), str) for k in ("tema", "chave", "situacao"))]
    return {**p, "buscas": certas, "nova": 0 <= time.time() - p["quando"] < VALE}


def pesquisar(jogo, forcar=False):
    """{jogo, quando, buscas, outras, alta, vistos, aviso}. Nunca falha e nunca passa de ``PRAZO`` segundos (e um pouco)."""
    jogo = limpar_jogo(jogo)
    antiga = guardada(jogo) if jogo else None
    if not jogo or tem_palavrao(jogo):
        return {"jogo": jogo, "quando": 0, "buscas": [], "outras": [], "alta": [], "vistos": [], "nova": False,
                "aviso": "Escreva o nome do jogo para pesquisar."}
    if antiga and antiga["nova"] and not forcar:
        return antiga
    # prazo contado de fora: um site que responde pingando não segura a pesquisa
    ex = ThreadPoolExecutor(6, thread_name_prefix="griot")
    perguntas = {ex.submit(sugestoes, f"{jogo} {p}".strip()): p for p in PERGUNTAS}
    alta = ex.submit(em_alta)
    chave = config.env("YOUTUBE_API_KEY")
    vistos = ex.submit(mais_vistos, jogo, chave) if chave else None
    todas = [*perguntas, alta] + ([vistos] if vistos else [])
    wait(todas, timeout=PRAZO)
    ex.shutdown(wait=False, cancel_futures=True)

    def resultado(f):
        try:
            return f.result(timeout=0) if f is not None and f.done() and not f.cancelled() else None
        except Exception:  # noqa: BLE001 - site fora do ar, resposta quebrada: segue com o que veio
            return None

    respostas = [(p, r) for f, p in perguntas.items() if (r := resultado(f))]
    respostas.sort(key=lambda x: PERGUNTAS.index(x[0]))
    if not respostas:
        _falhou[jogo] = time.time()
        aviso = "Sem resposta da internet agora."
        return {**antiga, "aviso": f"{aviso} Usando a última pesquisa."} if antiga else \
            {"jogo": jogo, "quando": 0, "buscas": [], "outras": [], "alta": [], "vistos": [], "nova": False,
             "aviso": f"{aviso} Usando as regras do próprio sistema."}
    buscas, outras = organizar(jogo, respostas)
    de_jogo = re.compile(r"\b(gta|minecraft|free fire|fortnite|valorant|roblox|playstation|xbox|nintendo|steam|game|gamer|jogo do ano)\b")
    pesquisa = {"jogo": jogo, "quando": time.time(), "buscas": buscas, "outras": outras, "vistos": resultado(vistos) or [],
                "alta": [a for a in resultado(alta) or [] if de_jogo.search(texto.normalizar(a)) and not _proibida(texto.normalizar(a))][:6]}
    try:
        timeline.salvar_json(_arquivo(jogo), pesquisa)
    except OSError:
        pass                                      # disco cheio: só não guarda
    return {**pesquisa, "nova": True}


def comecar(projeto, bus=None):
    """Pesquisa por trás, enquanto os outros agentes trabalham. Devolve o nome do jogo, ou None se não vai pesquisar."""
    if not ligada(projeto):
        return None
    jogo = limpar_jogo(projeto.get("jogo") or postagem.achar_jogo(projeto.get("nome"), projeto.get("entrada"))[0])
    if not jogo:
        return None

    def avisar(tipo, **dados):
        if bus:
            bus.publicar(tipo, AGENTE, **dados)

    def trabalho():
        try:
            avisar("agente", tarefa=f"Pesquisando o que está em alta de {jogo}", estado="trabalhando")
            p = pesquisar(jogo)
            if p["buscas"]:
                exemplos = ", ".join(b["tema"] for b in p["buscas"] if b["situacao"] != "geral")[:110] or p["buscas"][0]["tema"]
                avisar("log", nivel="ok", texto=f"O que estão procurando de {jogo}: {exemplos}.")
            if p.get("aviso"):
                avisar("log", nivel="info", texto=p["aviso"])
            avisar("agente", tarefa="Pesquisa pronta" if p["buscas"] else "Sem pesquisa hoje", estado="livre")
        finally:
            with _trava:
                _rodando.pop(jogo, None)

    with _trava:
        pronta = guardada(jogo)
        if jogo in _rodando or (pronta and pronta["nova"]) or time.time() - _falhou.get(jogo, 0) < DESCANSO:
            return jogo
        _rodando[jogo] = threading.Thread(target=trabalho, daemon=True)
        _rodando[jogo].start()
    return jogo


def para_o_corte(projeto, jogo, esperar=6.0):
    """A pesquisa do jogo para escrever os textos do corte, ou None. Espera no máximo ``esperar`` segundos."""
    if not jogo or not ligada(projeto):
        return None
    jogo = limpar_jogo(jogo)
    comecar({**projeto, "jogo": jogo})             # o jogo pode ter aparecido só na fala
    fio = _rodando.get(jogo)
    if fio:
        fio.join(esperar)
    return guardada(jogo)


# --------------------------------------------------------------------------- #
# Opcional: chave grátis do YouTube
# --------------------------------------------------------------------------- #
def _api(caminho, chave, **parametros):
    # a chave vai no cabeçalho, e não no endereço, para não aparecer em registro nenhum
    return _json(_pegar(f"https://www.googleapis.com/youtube/v3/{caminho}?{urllib.parse.urlencode(parametros)}",
                        cabecalhos={"X-Goog-Api-Key": chave}))


def _id(v):
    return v if isinstance(v, str) and re.fullmatch(r"[\w-]{11}", v) else None


def mais_vistos(jogo, chave):
    """Os vídeos curtos do jogo mais vistos na última semana: [{titulo, vistas, url, hashtags}]. Gasta 101 das 10.000 cotas do dia."""
    desde = datetime.fromtimestamp(time.time() - 7 * 86400, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = _api("search", chave, part="snippet", type="video", q=f"{jogo} shorts", videoDuration="short", order="viewCount",
             publishedAfter=desde, regionCode="BR", relevanceLanguage="pt", maxResults=15)
    ids = [i for v in r.get("items", []) if (i := _id((v.get("id") or {}).get("videoId")))]
    if not ids:
        return []
    out = []
    for v in _api("videos", chave, part="snippet,statistics", id=",".join(ids)).get("items", []):
        s = v.get("snippet") or {}
        titulo = str(s.get("title") or "")[:120]
        if not _id(v.get("id")) or _proibida(texto.normalizar(titulo)):
            continue
        tags = re.findall(r"#\w{3,30}", f"{titulo} {str(s.get('description') or '')[:500]}".lower())
        out.append({"titulo": titulo, "vistas": int((v.get("statistics") or {}).get("viewCount") or 0),
                    "url": f"https://www.youtube.com/shorts/{v['id']}",
                    "hashtags": [t for t in dict.fromkeys(tags) if not _proibida(texto.normalizar(t))][:6]})
    return sorted(out, key=lambda v: -v["vistas"])[:10]


# --------------------------------------------------------------------------- #
# O canal do dono
# --------------------------------------------------------------------------- #
def id_do_canal(link):
    """'UC…' a partir do link do canal (/channel/UC…, /@nome, @nome). ValueError com a explicação se não der."""
    link = str(link or "").strip()[:200]
    m = re.search(r"\b(UC[\w-]{22})\b", link)
    if m:
        return m.group(1)
    m = re.fullmatch(r"(?:https?://)?(?:(?:www|m)\.)?(?:youtube\.com/)?(@[\w.\-]{3,60}|(?:c|user)/[\w.\-]{1,60})(?:[/?].*)?", link)
    if not m:
        raise ValueError("Cole o link do canal, assim: https://www.youtube.com/@nomedocanal")
    try:
        pagina = _pegar(f"https://www.youtube.com/{urllib.parse.quote(m.group(1), safe='@/')}", prazo=6, limite=4_000_000)
    except urllib.error.HTTPError as e:
        raise ValueError("Não achei esse canal no YouTube. Confira o link." if e.code == 404
                         else "O YouTube não respondeu agora. Tente daqui a pouco.") from None
    m = re.search(rb'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"', pagina) \
        or re.search(rb'feeds/videos\.xml\?channel_id=(UC[\w-]{22})', pagina)
    if not m:
        raise ValueError("Não consegui abrir esse canal. No YouTube, abra o canal, clique em Compartilhar e em Copiar ID do canal, e cole aqui.")
    return m.group(1).decode()


def canal(link):
    """{nome, videos: [{titulo, vistas, por_dia, url, restrito}], leitura}: o que rendeu mais nos últimos vídeos do canal."""
    uc = id_do_canal(link)
    nomes = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015", "m": "http://search.yahoo.com/mrss/"}
    raiz = None
    for endereco in (f"playlist_id=UUSH{uc[2:]}", f"channel_id={uc}"):        # primeiro só os Shorts; se não tiver, todos
        try:
            lido = _xml(_pegar(f"https://www.youtube.com/feeds/videos.xml?{endereco}"))
        except (OSError, ValueError, ET.ParseError):
            continue
        if lido.find("a:entry", nomes) is not None:
            raiz = lido
            break
    if raiz is None:
        raise ValueError("O YouTube não devolveu os vídeos desse canal agora. Tente daqui a pouco.")
    videos = []
    for e in raiz.findall("a:entry", nomes)[:15]:
        vid = _id(e.findtext("yt:videoId", "", nomes))
        est = e.find(".//m:statistics", nomes)
        try:
            dias = max(0.5, (time.time() - datetime.fromisoformat(e.findtext("a:published", "", nomes)).timestamp()) / 86400)
            vistas = int(est.get("views")) if est is not None else 0
        except (ValueError, TypeError):
            continue
        if vid:
            videos.append({"id": vid, "titulo": (e.findtext("a:title", "", nomes) or "")[:120], "vistas": vistas,
                           "por_dia": round(vistas / dias, 1), "url": f"https://www.youtube.com/shorts/{vid}"})
    chave = config.env("YOUTUBE_API_KEY")
    if chave and videos:
        try:
            r = _api("videos", chave, part="contentDetails", id=",".join(v["id"] for v in videos))
            presos = {v.get("id") for v in r.get("items", [])
                      if ((v.get("contentDetails") or {}).get("contentRating") or {}).get("ytRating") == "ytAgeRestricted"}
            for v in videos:
                v["restrito"] = v["id"] in presos
        except (OSError, ValueError, KeyError):
            pass
    videos.sort(key=lambda v: -v["por_dia"])
    return {"nome": (raiz.findtext("a:author/a:name", "", nomes) or raiz.findtext("a:title", "", nomes) or "")[:80], "videos": videos,
            "leitura": _leitura(videos)}


def _leitura(videos):
    """O que os números dizem, em frases simples e sem exagerar (são no máximo 15 vídeos)."""
    if not videos:
        return []
    frases = []
    presos = [v for v in videos if v.get("restrito")]
    if presos:
        frases.append(f"{len(presos)} de {len(videos)} vídeos estão com restrição de idade: não aparecem para menor de 18 nem para quem está "
                      "sem conta. Conteste no YouTube Studio, em Conteúdo.")
    parados = sum(1 for v in videos if v["vistas"] < 20)
    if parados >= len(videos) * 0.6 and not presos:
        frases.append(f"{parados} de {len(videos)} vídeos têm menos de 20 visualizações. Isso costuma ser restrição, e não título: no YouTube "
                      "Studio, em Conteúdo, use o filtro Restrição de idade para conferir.")
    grupos = {}
    for v in videos:
        grupos.setdefault(postagem.situacao_do_tema(texto.normalizar(v["titulo"])), []).append(v["por_dia"])
    medias = {s: sum(x) / len(x) for s, x in grupos.items() if len(x) >= 3 and s != "geral"}
    resto = [v["por_dia"] for v in videos]
    if medias:
        s = max(medias, key=medias.get)
        geral = sum(resto) / len(resto)
        if medias[s] > geral * 1.3:
            frases.append(f"Os vídeos de {postagem.NOMES_SITUACAO[s]} renderam {medias[s]:.0f} visualizações por dia, contra {geral:.0f} da média "
                          "do canal.")
    return frases


def canal_guardado(link=None):
    """Lê (ou guarda) o link do canal em data/, que fica só neste computador."""
    arq = config.DATA / "_tendencias" / "_canal.json"
    if link is not None:
        timeline.salvar_json(arq, {"link": str(link)[:200]})
    lido = timeline.ler_json(arq, {})
    return str(lido.get("link") or "") if isinstance(lido, dict) else ""


# --------------------------------------------------------------------------- #
# A janela Tendências
# --------------------------------------------------------------------------- #
def ideias(pesquisa):
    """O que a janela mostra: por tema em alta, título e descrições prontos para copiar, e as hashtags de cada rede."""
    jogo = pesquisa.get("jogo") or None
    temas, usados = [], set()
    buscas = sorted(pesquisa.get("buscas") or [], key=lambda b: b["situacao"] == "geral")
    for k, b in enumerate(buscas[:10]):
        post = postagem.do_tema(jogo, b, usados, k)
        usados.add(postagem.chave_do_titulo(post["titulo"]))
        temas.append({"busca": f"{jogo} {b['tema']}", "situacao": postagem.NOMES_SITUACAO[b["situacao"]], **post})
    prontos = []
    for s in postagem.SITUACOES:                   # ganchos locais, um por situação: a janela nunca fica vazia
        gancho = postagem.escolher(s, jogo, int(time.time() // 86400), usados)      # muda a cada dia
        titulo = postagem.montar_titulo(jogo, gancho)
        usados.add(postagem.chave_do_titulo(titulo))
        prontos.append({"situacao": postagem.NOMES_SITUACAO[s], "titulo": titulo})
    return {"jogo": jogo, "quando": pesquisa.get("quando") or 0, "aviso": pesquisa.get("aviso"), "temas": temas, "titulos": prontos,
            "hashtags": postagem.hashtags_por_rede(jogo, [b["situacao"] for b in buscas[:3]]),
            "outras": pesquisa.get("outras") or [], "alta": pesquisa.get("alta") or [], "vistos": pesquisa.get("vistos") or [],
            "com_chave": bool(config.env("YOUTUBE_API_KEY"))}
