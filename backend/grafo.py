"""O mapa do código mostrado na aba "Cérebro do sistema".

Lido direto do índice do CodeGraph (``.codegraph/codegraph.db``, criado por
``npx @colbymchenry/codegraph init``). Sem esse índice, o sistema varre os
próprios arquivos Python e JS, para a aba nunca abrir vazia.
"""
import ast
import re
import shutil
import sqlite3
import subprocess
from . import config

BANCO = config.RAIZ / ".codegraph" / "codegraph.db"
TIPOS = ("file", "class", "function", "method", "route")
LIGACOES = ("contains", "calls", "imports", "instantiates", "references")
PASTAS_FORA = {".venv", "node_modules", ".git", "data", "input", "output", ".codegraph", "__pycache__", ".claude"}

# Nome em português de cada arquivo do sistema, para o Cérebro.
ARQUIVOS_PT = {
    "backend/__init__.py": "Pacote do servidor", "backend/__main__.py": "Ligar pelo terminal",
    "backend/agentes.py": "Agentes (nomes Marvel)", "backend/config.py": "Configurações e pastas",
    "backend/cortes.py": "Modo cortes (A.I.D.A.)", "backend/demo.py": "Demonstração",
    "backend/editor.py": "Editor profissional", "backend/efeitos.py": "Efeitos sonoros e trilhas",
    "backend/estilos.py": "Estilos visuais", "backend/events.py": "Eventos ao vivo",
    "backend/ffmpeg.py": "FFmpeg (vídeo)", "backend/graficos.py": "Gráficos (legendas e selos)",
    "backend/grafo.py": "Cérebro do sistema", "backend/llm.py": "Modelo de linguagem",
    "backend/pipeline/__init__.py": "Etapas (orquestração)", "backend/pipeline/s1_audio.py": "Etapa 1 · Áudio",
    "backend/pipeline/s2_roteiro.py": "Etapa 2 · Roteiro", "backend/pipeline/s3_cenas.py": "Etapa 3 · Cenas",
    "backend/pipeline/s4_trilha.py": "Etapa 4 · Trilha", "backend/pipeline/s5_legendas.py": "Etapa 5 · Legendas",
    "backend/pipeline/s6_montagem.py": "Etapa 6 · Montagem", "backend/pipeline/s7_render.py": "Etapa 7 · Renderização",
    "backend/server.py": "Servidor", "backend/sessao.py": "Sessão (projeto atual)",
    "backend/sintese.py": "Síntese de som", "backend/texto.py": "Texto em português",
    "backend/timeline.py": "Linha do tempo (modelo)", "iniciar.py": "Instalador e início",
    "tests/test_estudio.py": "Testes", "web/js/agentes.js": "Tela · agentes",
    "web/js/api.js": "Tela · conversa com o servidor", "web/js/app.js": "Tela · principal",
    "web/js/cartoes.js": "Tela · cartões", "web/js/config.js": "Tela · configurações",
    "web/js/cortes.js": "Tela · modo cortes", "web/js/diretor.js": "Tela · diretor das animações",
    "web/js/grafo.js": "Tela · cérebro", "web/js/inspetor.js": "Tela · inspetor de blocos",
    "web/js/paineis.js": "Tela · painéis", "web/js/preview.js": "Tela · prévia 9:16",
    "web/js/store.js": "Tela · estado", "web/js/timeline.js": "Tela · linha do tempo",
    "web/js/util.js": "Tela · ajudantes",
}
# Nomes do código que ainda são siglas ou palavras em inglês, com o sentido em português.
NOMES_PT = {
    "main": "principal", "env": "variável do .env", "info": "dados da mídia", "q": "encaixar no quadro",
    "esc": "proteger texto", "el": "criar elemento", "$": "buscar elemento", "$$": "buscar elementos",
    "D": "duração na velocidade", "R": "resposta falsa (teste)", "read": "ler (teste)", "layout": "posições na esfera",
    "pos": "posição", "vaga": "lugar livre", "fluxo": "fluxo ao vivo", "_hash": "impressão digital",
    "_script": "roteiro do FFmpeg", "_par": "número par", "_ffmpeg_pipe": "canal do FFmpeg", "_grad": "degradê",
    "_rgb": "cor RGB", "_pip": "cartão do apresentador", "_json": "ler JSON", "_post": "enviar pedido",
    "_anthropic": "modelo Anthropic", "_gemini": "modelo Gemini", "_openai": "modelo OpenAI", "_ollama": "modelo Ollama",
    "__init__": "criação do objeto", "__enter__": "entrar no bloco", "__exit__": "sair do bloco",
    "clamp": "limitar", "sleep": "esperar", "emReplay": "em revisão", "curva_ease": "curva de suavização",
    "ondaCanvas": "tela da onda", "tlVazio": "linha do tempo vazia", "pxPorSeg": "pixels por segundo",
    "test_openverse_search_parses_results": "teste: busca do Openverse",
}
METODOS_HTTP = {"GET": "Lê", "POST": "Envia", "PUT": "Envia arquivo", "PATCH": "Altera", "DELETE": "Apaga"}


def rotulo(no):
    """Nome em português de uma peça do Cérebro (o nome real do código fica nos detalhes)."""
    nome, tipo = no["nome"], no["tipo"]
    if tipo == "file":
        return ARQUIVOS_PT.get(no["arquivo"], nome)
    if tipo == "route":
        metodo, _, caminho = nome.partition(" ")
        return f"{METODOS_HTTP.get(metodo, metodo)} {caminho}"
    if nome in NOMES_PT:
        return NOMES_PT[nome]
    if nome.startswith("test_"):
        return "teste: " + nome[5:].replace("_", " ")
    legivel = re.sub(r"(?<=[a-zà-ú])(?=[A-Z])", " ", nome.strip("_")).replace("_", " ").lower()
    return legivel or nome

_cache = {"chave": None, "grafo": None}


def grupo(caminho):
    """De que parte do sistema é um arquivo (define a cor dele na esfera)."""
    if caminho.startswith("backend/pipeline/"):
        return "etapas"
    for prefixo, nome in (("backend/", "servidor"), ("web/", "tela"), ("tests/", "testes"), (".claude/", "skills")):
        if caminho.startswith(prefixo):
            return nome
    return "raiz"


def _do_codegraph():
    con = sqlite3.connect(f"file:{BANCO}?mode=ro", uri=True)
    try:
        marcas = ",".join("?" * len(TIPOS))
        linhas = con.execute(
            f"SELECT id, kind, name, file_path, start_line FROM nodes WHERE kind IN ({marcas})", TIPOS).fetchall()  # nosec B608 - só marcas "?", valores ligados
        indice = {}
        nos = []
        for id_, tipo, nome, arquivo, linha in linhas:
            if arquivo.startswith(".claude/"):
                continue            # skills de terceiros (em inglês): não fazem parte do sistema
            indice[id_] = len(nos)
            nos.append({"nome": nome, "tipo": tipo, "arquivo": arquivo, "linha": linha, "grupo": grupo(arquivo)})
        marcas = ",".join("?" * len(LIGACOES))
        arestas = set()
        for origem, destino, tipo in con.execute(
                f"SELECT source, target, kind FROM edges WHERE kind IN ({marcas})", LIGACOES):  # nosec B608 - só marcas "?"
            a, b = indice.get(origem), indice.get(destino)
            if a is not None and b is not None and a != b:
                arestas.add((a, b, tipo))
        return nos, sorted(arestas)
    finally:
        con.close()


def _arquivos():
    for p in sorted(config.RAIZ.rglob("*")):
        rel = p.relative_to(config.RAIZ)
        if any(parte in PASTAS_FORA for parte in rel.parts):
            continue
        if p.suffix in (".py", ".js") and p.is_file():
            yield rel.as_posix(), p


def _varredura():
    """Reserva sem CodeGraph: arquivos, funções e classes, ligados pelo nome."""
    nos, arestas, por_nome, chamadas = [], set(), {}, []

    def novo(nome, tipo, arquivo, linha):
        nos.append({"nome": nome, "tipo": tipo, "arquivo": arquivo, "linha": linha, "grupo": grupo(arquivo)})
        return len(nos) - 1

    for rel, caminho in _arquivos():
        texto = caminho.read_text(encoding="utf-8", errors="replace")
        arq = novo(caminho.name, "file", rel, 1)
        if caminho.suffix == ".py":
            try:
                arvore = ast.parse(texto)
            except SyntaxError:
                continue
            for n in ast.walk(arvore):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    i = novo(n.name, "class" if isinstance(n, ast.ClassDef) else "function", rel, n.lineno)
                    arestas.add((arq, i, "contains"))
                    por_nome.setdefault(n.name, i)
                    for c in ast.walk(n):
                        if isinstance(c, ast.Call):
                            alvo = c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, "id", None)
                            if alvo:
                                chamadas.append((i, alvo))
        else:
            for m in re.finditer(r"(?:function\s+(\w+)|(?:const|let)\s+(\w+)\s*=\s*(?:async\s*)?\()", texto):
                nome = m.group(1) or m.group(2)
                i = novo(nome, "function", rel, texto.count("\n", 0, m.start()) + 1)
                arestas.add((arq, i, "contains"))
                por_nome.setdefault(nome, i)
    for origem, nome in chamadas:
        destino = por_nome.get(nome)
        if destino is not None and destino != origem:
            arestas.add((origem, destino, "calls"))
    return nos, sorted(arestas)


def grafo():
    """{fonte, nos: [...], arestas: [[a, b, tipo]]}. Guardado em memória até o índice mudar."""
    usa_codegraph = BANCO.is_file()
    chave = ("codegraph", BANCO.stat().st_mtime) if usa_codegraph else ("varredura", None)
    if chave != _cache["chave"] or chave[0] == "varredura":
        try:
            nos, arestas = _do_codegraph() if usa_codegraph else _varredura()
            fonte = "codegraph" if usa_codegraph else "varredura"
        except sqlite3.Error:
            nos, arestas = _varredura()
            fonte = "varredura"
        for no in nos:
            no["rotulo"] = rotulo(no)
        _cache.update(chave=chave, grafo={
            "fonte": fonte, "nos": nos, "arestas": [list(a) for a in arestas],
            "grupos": sorted({n["grupo"] for n in nos}),
        })
    return _cache["grafo"]


def comando_codegraph():
    """O comando que atualiza o índice do CodeGraph, ou None quando falta o Node."""
    if shutil.which("codegraph"):
        return ["codegraph"]
    npx = shutil.which("npx")
    return [npx, "-y", "@colbymchenry/codegraph@1.6.5"] if npx else None


def atualizar():
    """Roda `codegraph init` (primeira vez) ou `codegraph sync`. Devolve (ok, mensagem)."""
    base = comando_codegraph()
    if not base:
        return False, "Instale o Node.js (nodejs.org) para usar o CodeGraph. Enquanto isso, o cérebro vem da varredura do sistema."
    acao = ["sync"] if BANCO.is_file() else ["init", "-y"]
    try:
        r = subprocess.run(base + acao, cwd=config.RAIZ, capture_output=True, text=True, timeout=600,
                           env={**__import__("os").environ, "CODEGRAPH_TELEMETRY": "0"})
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"O CodeGraph não respondeu: {e}"
    if r.returncode != 0:
        return False, (r.stderr or r.stdout).strip()[-400:] or "O CodeGraph falhou."
    _cache["chave"] = None
    return True, "Cérebro atualizado."
