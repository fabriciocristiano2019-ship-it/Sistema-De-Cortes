"""Biblioteca salva no GitHub: cada vídeo pronto vai para o repositório do dono, o mesmo do programa (escolha dele).

Se o repositório estiver público, qualquer pessoa vê e baixa os vídeos. Por isso o sistema só envia para um
repositório público se o dono confirmar na tela. Se era privado e virar público, o envio para.

* **Ramo ``biblioteca``:** a lista fica num ramo só dela, sem nada em comum com o ``main``. O programa nunca é mexido.
* **Vídeos:** ficam nas "Releases", uma por rodada de cortes. O GitHub aceita até 2 GB por arquivo ali, sem limite de total.
  No histórico do git os vídeos deixariam o repositório pesado para sempre.
* **Página da Biblioteca (README.md do ramo):** a lista com o link de cada vídeo e os textos para copiar, também pelo celular.
* **catalogo.json:** os mesmos dados para o sistema. Num PC novo, ele continua de onde parou.

A chave fica só no .env (GITHUB_BIBLIOTECA). Ela mexe só nesse repositório e nunca volta para a tela.
Nada é apagado do GitHub: vídeo refeito entra com outro nome.
"""
import base64
import hashlib
import http.client
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

from . import biblioteca, config, timeline

API = "https://api.github.com"
ENVIO = "https://uploads.github.com"
REPOSITORIO = "Sistema-De-Cortes"
RAMO = "biblioteca"
CHAVE = re.compile(r"github_pat_[A-Za-z0-9_]{20,250}")
MAIOR = 2 * 1024 ** 3 - 1            # bytes por arquivo numa release
POR_LANCAMENTO = 900                 # o GitHub aceita 1000 arquivos por release
SO_LE = "A chave não pode gravar nesse repositório. Crie outra com “Contents” em “Read and write”."
NA_PAGINA = 80                       # vídeos na página inicial; os mais antigos ficam nas Releases
ESPERA = 600                         # s até tentar de novo depois de um erro de internet
PAUSA_ENTRE_TENTATIVAS = 3
CRIAR_CHAVE = "https://github.com/settings/personal-access-tokens/new?" + urllib.parse.urlencode(
    {"name": "Sistema de Cortes", "description": "Salva a Biblioteca. Marque só o repositório " + REPOSITORIO, "expires_in": 366,
     "contents": "write"})

_trava = threading.RLock()
_acorda = threading.Event()
_linha = None
_agora = {"fase": "parado", "video": "", "feito": 0.0, "erro": ""}


class ErroGitHub(Exception):
    def __init__(self, codigo, msg, esperar=0):
        super().__init__(msg)
        self.codigo, self.esperar = codigo, esperar


class Publico(ErroGitHub):
    def __init__(self, repo):
        super().__init__(409, "O repositório está público: qualquer pessoa veria os seus vídeos, então parei de enviar. "
                              "Deixe ele privado no GitHub, ou ligue de novo e confirme.")
        self.repo = repo


class Pausado(Exception):
    pass


# --------------------------------------------------------------------------- #
# Conversa com o GitHub
# --------------------------------------------------------------------------- #
class _SemDesvio(urllib.request.HTTPRedirectHandler):
    """A chave não acompanha desvio para outro endereço."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _permitido(url):
    return url.startswith((API + "/", ENVIO + "/"))


def _pedir(metodo, url, corpo=None, arquivo=None, tamanho=0, tipo="application/json", chave=None, prazo=60):
    """O JSON da resposta. Erro vira ``ErroGitHub`` com uma mensagem em português."""
    url = url if url.startswith("https://") or url.startswith("http://") else API + url
    if not _permitido(url):
        raise ValueError("Endereço fora do GitHub.")
    cab = {"Authorization": f"Bearer {chave or config.env('GITHUB_BIBLIOTECA')}", "Accept": "application/vnd.github+json",
           "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "sistema-de-cortes"}
    dados = arquivo
    if corpo is not None:
        dados = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
    if dados is not None:
        cab["Content-Type"] = tipo
        cab["Content-Length"] = str(tamanho if arquivo is not None else len(dados))
    pedido = urllib.request.Request(url, data=dados, method=metodo, headers=cab)
    try:
        with urllib.request.build_opener(_SemDesvio).open(pedido, timeout=prazo) as r:
            cru = r.read(20_000_000)
            return json.loads(cru) if cru else {}
    except urllib.error.HTTPError as e:
        raise _explicar(e) from None
    except (ValueError, http.client.HTTPException):
        raise ErroGitHub(0, "O GitHub respondeu algo que não entendi. Tento de novo daqui a pouco.") from None


def _explicar(e):
    try:
        detalhe = str(json.loads(e.read(100_000)).get("message") or "")
    except (ValueError, OSError, AttributeError):
        detalhe = ""
    espera = e.headers.get("retry-after") if e.headers else None
    if e.code == 401:
        return ErroGitHub(401, "O GitHub não aceitou a chave: ela venceu, foi apagada ou foi copiada pela metade. Crie outra e cole de novo.")
    if e.code in (403, 429) and (espera or "rate limit" in detalhe.lower()):
        seg = int(espera) if str(espera or "").isdigit() else 900
        return ErroGitHub(429, "O GitHub pediu uma pausa. Continuo sozinho daqui a pouco.", min(3600, seg))
    if e.code == 403:
        return ErroGitHub(403, SO_LE)
    if e.code in (301, 302, 307, 308):
        return ErroGitHub(e.code, f"O repositório mudou de nome no GitHub. Volte o nome para {REPOSITORIO}.")
    if e.code >= 500:
        return ErroGitHub(e.code, "O GitHub está fora do ar agora. Tento de novo daqui a pouco.")
    return ErroGitHub(e.code, f"O GitHub recusou o pedido (erro {e.code}).")


# --------------------------------------------------------------------------- #
# O que já foi salvo (output/.github.json)
# --------------------------------------------------------------------------- #
def _arquivo():
    return config.OUTPUT / ".github.json"


def _ler():
    d = timeline.ler_json(_arquivo(), {})
    d = d if isinstance(d, dict) else {}
    salvos = d.get("salvos")
    d["salvos"] = {k: v for k, v in salvos.items() if isinstance(v, dict)} if isinstance(salvos, dict) else {}
    return d


def _gravar(**mudou):
    with _trava:
        _pausa["em"] = float("-inf")
        d = {**_ler(), **mudou}
        config.OUTPUT.mkdir(parents=True, exist_ok=True)
        timeline.salvar_json(_arquivo(), d)
        return d


def _guardar_video(chave, dados):
    with _trava:
        salvos = _ler()["salvos"]
        salvos[chave] = {**salvos.get(chave, {}), **dados}
        _gravar(salvos=salvos)


def ligada():
    return bool(config.env("GITHUB_BIBLIOTECA") and _ler().get("repo"))


def videos():
    """Os vídeos prontos que devem ir para o GitHub, do mais novo para o mais antigo.

    O .txt é escrito depois do vídeo: sem ele (e com arquivo recente), o vídeo ainda está sendo gravado.
    """
    lista = []
    for v in biblioteca.listar():
        arq = config.OUTPUT / v["chave"]
        if v["grupo"].startswith("demonstracao-"):
            continue
        if not arq.with_suffix(".txt").exists() and time.time() - v["quando"] < 900:
            continue
        try:
            v["bytes"] = arq.stat().st_size
        except OSError:
            continue
        if 0 < v["bytes"] <= MAIOR:
            lista.append(v)
    return lista


def _salvo(v, salvos):
    s = salvos.get(v["chave"])
    return bool(s and s.get("bytes") == v["bytes"] and s.get("link"))


def estado():
    """O que a tela mostra. A chave nunca aparece aqui."""
    d = _ler()
    salvos = d["salvos"]
    lista = videos()
    faltam = [v for v in lista if not _salvo(v, salvos)]
    repo = d.get("repo") or ""
    return {"ligada": ligada(), "pausada": bool(d.get("pausada")), "repo": repo, "url": f"https://github.com/{repo}/tree/{RAMO}" if repo else "",
            "total": len(lista), "salvos": len(lista) - len(faltam), "faltam_mb": round(sum(v["bytes"] for v in faltam) / 1e6),
            "links": {v["chave"]: salvos[v["chave"]]["link"] for v in lista if _salvo(v, salvos)},
            "criar_chave": CRIAR_CHAVE, "publico": bool(d.get("publico")), **_agora}


# --------------------------------------------------------------------------- #
# Ligar e desligar
# --------------------------------------------------------------------------- #
def ligar(chave, publico=False):
    """Confere a chave e o repositório, grava a chave no .env e começa a salvar.

    Repositório público sem ``publico=True``: não grava nada e devolve ``confirmar_publico``, para a tela perguntar ao dono.
    """
    chave = str(chave or "").strip()
    if not CHAVE.fullmatch(chave):
        raise ValueError("Essa não parece a chave do GitHub. Ela começa com github_pat_ e aparece uma vez só, logo depois de criar.")
    repo = config.env("GITHUB_BIBLIOTECA_REPO")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo or ""):
        repo = f"{_pedir('GET', '/user', chave=chave)['login']}/{REPOSITORIO}"
    try:
        repo = _conferir(repo, chave, publico)
    except Publico as e:
        return {**estado(), "confirmar_publico": True, "ajustes": f"https://github.com/{e.repo}/settings"}
    # uma gravação de verdade: se a chave só puder ler, isso aparece agora, e não no meio do envio
    antigos = {} if _criar_ramo(repo, chave) else _catalogo_do_github(repo, chave)
    _gravar_arquivo(repo, "catalogo.json", _json({"salvos": antigos}), chave, sempre=True)
    config.gravar_env("GITHUB_BIBLIOTECA", chave)
    with _trava:
        d = _ler()
        locais = d["salvos"] if d.get("repo") == repo else {}
        _gravar(repo=repo, publico=bool(publico), pausada=False, salvos={**antigos, **locais})
    _agora.update(fase="parado", erro="", video="", feito=0.0)
    acordar()
    return estado()


def _conferir(repo, chave=None, publico=False):
    """O nome certo do repositório. Recusa se ele não existir, não aceitar gravação ou estiver público sem o dono ter confirmado."""
    try:
        r = _pedir("GET", f"/repos/{repo}", chave=chave)
    except ErroGitHub as e:
        if e.codigo == 404:
            raise ErroGitHub(404, f"Não achei o repositório {repo.split('/')[1]}. Ao criar a chave, escolha "
                                  f"“Only select repositories” e marque ele.") from None
        raise
    if r.get("private") is not True and not publico:
        raise Publico(r.get("full_name") or repo)
    if r.get("archived") or not (r.get("permissions") or {}).get("push", True):
        raise ErroGitHub(403, SO_LE)
    return r.get("full_name") or repo


def desligar():
    """Tira a chave deste computador. O que já está no GitHub continua lá."""
    config.gravar_env("GITHUB_BIBLIOTECA", "")
    _gravar(repo="", pausada=False, publico=False)
    _agora.update(fase="parado", erro="", video="", feito=0.0)
    return estado()


def pausar(sim=True):
    _gravar(pausada=bool(sim))
    if sim:
        _agora.update(fase="parado", video="", feito=0.0, erro="")
    else:
        acordar()
    return estado()


# --------------------------------------------------------------------------- #
# Envio, numa linha de trabalho separada: nunca segura um corte
# --------------------------------------------------------------------------- #
def acordar():
    """Tem vídeo novo ou situação nova: salva em segundo plano. Não faz nada se o GitHub não estiver ligado."""
    global _linha
    if not ligada() or _ler().get("pausada"):
        return False
    with _trava:
        _acorda.set()
        if _linha is None or not _linha.is_alive():
            _linha = threading.Thread(target=_trabalhar, daemon=True, name="github")
            _linha.start()
    return True


def _trabalhar():
    espera = None
    while True:
        _acorda.wait(espera)
        _acorda.clear()
        espera = None
        if not ligada() or _ler().get("pausada"):
            continue
        try:
            _agora.update(erro="")
            salvar_tudo()
            _agora.update(fase="parado", video="", feito=0.0)
        except Pausado:
            _agora.update(fase="parado", video="", feito=0.0)
        except ErroGitHub as e:
            _agora.update(fase="erro", video="", feito=0.0, erro=str(e))
            if e.codigo in (0, 429) or e.codigo >= 500:
                espera = e.esperar or ESPERA                 # passa sozinho; os outros erros precisam do dono
        except OSError:
            _agora.update(fase="erro", video="", feito=0.0, erro="Sem conexão com o GitHub agora. Tento de novo em 10 minutos.")
            espera = ESPERA
        except Exception as e:                               # nada aqui pode deixar a tela presa em "salvando"
            _agora.update(fase="erro", video="", feito=0.0, erro=f"Erro inesperado ao salvar no GitHub ({type(e).__name__}).")


def salvar_tudo():
    """Envia o que falta e atualiza a página inicial. Vídeo novo que ficar pronto no meio entra na mesma leva."""
    d = _ler()
    repo = _conferir(d["repo"], publico=bool(d.get("publico")))      # a cada leva: se o repositório virar público, para
    _criar_ramo(repo)
    tentados, mudou = set(), False
    while True:
        if _parar_agora():
            raise Pausado()
        salvos = _ler()["salvos"]
        lista = videos()
        v = next((x for x in lista if not _salvo(x, salvos) and x["chave"] not in tentados), None)
        if v is None:
            break
        tentados.add(v["chave"])
        _agora.update(fase="salvando", video=v["titulo"], feito=0.0)
        try:
            _salvar_video(repo, v)
        except FileNotFoundError:
            continue                                         # apagado ou renomeado no meio
        mudou = True
    _anotar_situacoes(lista)
    if mudou:
        _agora.update(fase="salvando", video="a lista de vídeos", feito=1.0)
    _publicar_lista(repo)


def _anotar_situacoes(lista):
    with _trava:
        salvos = _ler()["salvos"]
        for v in lista:
            if v["chave"] in salvos:
                salvos[v["chave"]]["situacao"] = v["situacao"]
        _gravar(salvos=salvos)


def _salvar_video(repo, v):
    arq = config.OUTPUT / v["chave"]
    lanc, prontos = _lancamento(repo, v)
    nome = _nome(v)
    ativo = _enviar(repo, lanc, prontos, arq, nome, v["nome"], "video/mp4")
    txt = arq.with_suffix(".txt")
    if txt.exists():
        _enviar(repo, lanc, prontos, txt, ativo["name"].rsplit(".", 1)[0] + ".txt", txt.name, "text/plain; charset=utf-8", com_progresso=False)
    _guardar_video(v["chave"], {
        "bytes": v["bytes"], "nome": ativo["name"], "etiqueta": lanc["tag_name"], "corte": v["corte"], "grupo": v["grupo"],
        "link": f"https://github.com/{repo}/releases/download/{urllib.parse.quote(lanc['tag_name'])}/{urllib.parse.quote(ativo['name'])}",
        "titulo": v["titulo"], "instagram": v["instagram"], "youtube": v["youtube"], "tiktok": v["tiktok"],
        "situacao": v["situacao"], "quando": v["quando"]})


def _nome(v):
    """'corte-03-fuga-da-policia.mp4': o GitHub troca acento e espaço por ponto, então o nome já vai simples."""
    base = re.sub(r"[^a-z0-9]+", "-", _sem_acento(re.sub(r"\.mp4$", "", v["nome"], flags=re.I)).lower()).strip("-")[:80].strip("-")
    return (f"corte-{v['corte']:02d}-" if v["corte"] else "") + (base or "video") + ".mp4"


def _sem_acento(t):
    import unicodedata
    return unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode()


def _lancamento(repo, v):
    """(release da rodada, arquivos que já estão nela). Cria a release se ainda não existir."""
    base = re.sub(r"[^a-z0-9_-]+", "-", _sem_acento(v["grupo"] or "videos-soltos").lower()).strip("-_")[:80] or "videos"
    for k in range(1, 50):
        etiqueta = base if k == 1 else f"{base}-parte-{k}"
        try:
            lanc = _pedir("GET", f"/repos/{repo}/releases/tags/{etiqueta}")
        except ErroGitHub as e:
            if e.codigo != 404:
                raise
            lanc = _pedir("POST", f"/repos/{repo}/releases", {"tag_name": etiqueta, "name": _nome_do_grupo(etiqueta), "target_commitish": RAMO, "make_latest": "false",
                                                             "body": "Cortes do Sistema de Cortes. Os textos para postar estão no ramo biblioteca."})
        prontos = _arquivos(repo, lanc)
        if len(prontos) < POR_LANCAMENTO:
            return lanc, prontos
    raise ErroGitHub(409, "Muitos vídeos na mesma pasta.")


def _nome_do_grupo(etiqueta):
    m = re.match(r"^(.*)_(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(.*)$", etiqueta)
    if not m:
        return etiqueta.replace("-", " ")
    return f"{m[1].replace('-', ' ')} · {m[4]}/{m[3]}/{m[2]} {m[5]}:{m[6]}{m[7].replace('-', ' ')}"


class _Leitor:
    """O arquivo sendo enviado: anota o quanto já foi e para se o dono pausar."""

    def __init__(self, f, tamanho, mostrar):
        self.f, self.tamanho, self.lido, self.mostrar = f, tamanho, 0, mostrar
        self.conta = hashlib.sha256()

    def read(self, n=-1):
        if _parar_agora():
            raise Pausado()
        parte = self.f.read(max(n, 262144) if n > 0 else n)
        self.lido += len(parte)
        self.conta.update(parte)
        if self.mostrar:
            _agora["feito"] = round(self.lido / max(1, self.tamanho), 3)
        return parte


_pausa = {"em": float("-inf"), "sim": False}


def _parar_agora():
    """O dono pausou ou desligou? (olha o arquivo no máximo duas vezes por segundo)"""
    if time.monotonic() - _pausa["em"] > 0.5:
        _pausa.update(em=time.monotonic(), sim=bool(_ler().get("pausada")) or not ligada())
    return _pausa["sim"]


def _enviar(repo, lanc, prontos, arq, nome, rotulo, tipo, com_progresso=True):
    """O arquivo na release. Se já estiver lá igual, não envia de novo; o que ficou pela metade é refeito."""
    for tentativa in (1, 2, 3):
        if tentativa > 1:                                    # a internet caiu no meio: o arquivo pode ter chegado ou não
            time.sleep(PAUSA_ENTRE_TENTATIVAS * (tentativa - 1))
            prontos[:] = _arquivos(repo, lanc)
        livre, igual = _nome_livre(repo, prontos, arq, nome)
        if igual:
            return igual
        tamanho = arq.stat().st_size
        url = f"{ENVIO}/repos/{repo}/releases/{int(lanc['id'])}/assets?" + urllib.parse.urlencode({"name": livre, "label": rotulo[:200]})
        try:
            with open(arq, "rb") as f:
                leitor = _Leitor(f, tamanho, com_progresso)
                feito = _pedir("POST", url, arquivo=leitor, tamanho=tamanho, tipo=tipo, prazo=120)
        except FileNotFoundError:
            raise
        except (ErroGitHub, OSError) as e:
            if getattr(e, "codigo", 0) not in (0, 422, 500, 502, 503, 504) or tentativa == 3:
                raise
            continue
        if feito.get("size") == tamanho and feito.get("digest") in (None, "", f"sha256:{leitor.conta.hexdigest()}"):
            prontos.append(feito)
            return feito
        _pedir("DELETE", f"/repos/{repo}/releases/assets/{int(feito['id'])}")
    raise ErroGitHub(0, "O arquivo chegou diferente no GitHub. Tento de novo daqui a pouco.")


def _nome_livre(repo, prontos, arq, nome):
    """(nome para enviar, None), ou (None, arquivo que já está lá igualzinho). Nunca troca um vídeo que já foi salvo."""
    tamanho, resumo = arq.stat().st_size, None
    tronco, ext = nome.rsplit(".", 1)
    for k in range(1, 200):
        nome = f"{tronco}.{ext}" if k == 1 else f"{tronco}-v{k}.{ext}"
        ja = next((a for a in prontos if a.get("name") == nome), None)
        if ja is None:
            return nome, None
        if ja.get("state") != "uploaded":                    # sobra de um envio que caiu: o GitHub diz que pode apagar
            _pedir("DELETE", f"/repos/{repo}/releases/assets/{int(ja['id'])}")
            prontos.remove(ja)
            return nome, None
        if ja.get("size") == tamanho:
            resumo = resumo or _sha256(arq)
            if ja.get("digest") in (None, "", f"sha256:{resumo}"):
                return None, ja
    raise ErroGitHub(409, "Muitas versões do mesmo vídeo.")


def _arquivos(repo, lanc):
    prontos = []
    for pagina in range(1, 12):
        parte = _pedir("GET", f"/repos/{repo}/releases/{int(lanc['id'])}/assets?per_page=100&page={pagina}")
        prontos += parte
        if len(parte) < 100:
            break
    return prontos


def _sha256(arq):
    conta = hashlib.sha256()
    with open(arq, "rb") as f:
        for parte in iter(lambda: f.read(1 << 20), b""):
            conta.update(parte)
    return conta.hexdigest()


# --------------------------------------------------------------------------- #
# Página inicial e catálogo
# --------------------------------------------------------------------------- #
def _json(x):
    return json.dumps(x, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def _criar_ramo(repo, chave=None):
    """Cria o ramo da Biblioteca, sem passado e sem os arquivos do programa. False se ele já existe."""
    try:
        _pedir("GET", f"/repos/{repo}/git/ref/heads/{RAMO}", chave=chave)
        return False
    except ErroGitHub as e:
        if e.codigo != 404:
            raise
    texto = "# Biblioteca de cortes\n\nOs vídeos do Sistema de Cortes vão aparecer aqui.\n"
    try:
        arvore = _pedir("POST", f"/repos/{repo}/git/trees", {"tree": [
            {"path": "README.md", "mode": "100644", "type": "blob", "content": texto}]}, chave=chave)
        ponto = _pedir("POST", f"/repos/{repo}/git/commits", {"message": "Começa a Biblioteca", "tree": arvore["sha"], "parents": []}, chave=chave)
        _pedir("POST", f"/repos/{repo}/git/refs", {"ref": f"refs/heads/{RAMO}", "sha": ponto["sha"]}, chave=chave)
    except ErroGitHub as e:
        if e.codigo == 404:                                  # chave que só lê: o GitHub responde "não achei"
            raise ErroGitHub(403, SO_LE) from None
        raise
    return True


def _catalogo_do_github(repo, chave=None):
    """Os vídeos que já estavam no catálogo do repositório."""
    try:
        r = _pedir("GET", f"/repos/{repo}/contents/catalogo.json?ref={RAMO}", chave=chave)
    except ErroGitHub as e:
        if e.codigo == 404:
            return {}
        raise
    if not r.get("content") and r.get("sha"):                # passou de 1 MB: vem pelo outro endereço
        r = _pedir("GET", f"/repos/{repo}/git/blobs/{urllib.parse.quote(str(r['sha']))}", chave=chave)
    try:
        lido = json.loads(base64.b64decode(r.get("content") or ""))["salvos"]
        return {str(k): v for k, v in lido.items() if isinstance(v, dict) and str(v.get("link", "")).startswith("https://github.com/")}
    except (ValueError, KeyError, TypeError, AttributeError):
        return {}


def _gravar_arquivo(repo, nome, texto, chave=None, sempre=False):
    """Grava um arquivo no repositório, só se ele mudou (ou ``sempre``, para testar a chave). True se gravou."""
    dados = texto.encode("utf-8")
    assinatura = hashlib.sha1(b"blob %d\0" % len(dados) + dados).hexdigest()       # a mesma conta que o git faz
    for tentativa in (1, 2):
        corpo = {"message": f"Atualiza {nome}", "branch": RAMO, "content": base64.b64encode(dados).decode()}
        try:
            atual = _pedir("GET", f"/repos/{repo}/contents/{nome}?ref={RAMO}", chave=chave)
            if atual.get("sha") == assinatura and not sempre:
                return False
            corpo["sha"] = atual.get("sha")
        except ErroGitHub as e:
            if e.codigo not in (404, 409):
                raise
        try:
            _pedir("PUT", f"/repos/{repo}/contents/{nome}", corpo, chave=chave)
            return True
        except ErroGitHub as e:
            if e.codigo == 404:                              # chave que só lê: o GitHub responde "não achei"
                raise ErroGitHub(403, SO_LE) from None
            if e.codigo not in (409, 422) or tentativa == 2:
                raise


def _publicar_lista(repo):
    salvos = _ler()["salvos"]
    if salvos:
        _gravar_arquivo(repo, "catalogo.json", _json({"salvos": salvos}))
        _gravar_arquivo(repo, "README.md", pagina(repo, salvos))


def _limpo(t):
    """Título numa linha, sem nada que o GitHub entenda como formatação, link ou menção."""
    t = re.sub(r"#\S+", " ", str(t or "")).replace("@", "")
    return re.sub(r"([\\`*_\[\]<>|~])", r"\\\1", re.sub(r"\s+", " ", t)).strip() or "Vídeo"


def _bloco(nome, t):
    t = re.sub(r"`{3,}", "", str(t or "")).strip()
    return f"{nome}\n\n```text\n{t}\n```\n" if t else ""


def pagina(repo, salvos):
    """O README.md: abre no celular, com o link do vídeo e os textos com botão de copiar (o próprio GitHub põe)."""
    ordem = sorted(salvos.values(), key=lambda s: -float(s.get("quando") or 0))
    nomes = {"aprovado": "Aprovados, prontos para postar", "revisar": "Para revisar", "publicado": "Publicados"}
    partes = ["# Biblioteca de cortes\n", f"{len(ordem)} vídeo(s) salvos pelo Sistema de Cortes. "
              f"[Ver todas as pastas](https://github.com/{repo}/releases)\n"]
    if len(ordem) > NA_PAGINA:
        partes.append(f"Aqui estão os {NA_PAGINA} mais novos. Os outros estão em \"Ver todas as pastas\".\n")
    for situacao, nome in nomes.items():
        grupo = [s for s in ordem[:NA_PAGINA] if (s.get("situacao") or "revisar") == situacao]
        if not grupo:
            continue
        partes.append(f"## {nome}\n")
        for s in grupo:
            corte = f"Corte {s['corte']}: " if s.get("corte") else ""
            dia = datetime.fromtimestamp(float(s.get("quando") or 0)).strftime("%d/%m/%Y")
            partes.append(f"### {corte}{_limpo(s.get('titulo'))}\n\n**[Baixar o vídeo]({s['link']})** · {s.get('bytes', 0) / 1e6:.0f} MB · {dia}\n")
            partes.append(_bloco("Título", s.get("titulo")) + "".join(
                _bloco(rede, s.get(rede.lower())) for rede in ("Instagram", "YouTube", "TikTok")))
    return "\n".join(partes)
