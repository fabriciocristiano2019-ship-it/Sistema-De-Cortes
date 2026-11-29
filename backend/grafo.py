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
PASTAS_FORA = {".venv", "node_modules", ".git", "data", "input", "output", ".codegraph", "__pycache__"}

_cache = {"chave": None, "grafo": None}


def grupo(caminho):
    """De que parte do sistema é um arquivo (define a cor dele na esfera)."""
    if caminho.startswith("backend/pipeline/"):
        return "pipeline"
    for prefixo, nome in (("backend/", "backend"), ("web/", "web"), ("tests/", "testes"), (".claude/", "skills")):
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
        return False, "Instale o Node.js (nodejs.org) para usar o CodeGraph. Enquanto isso, o grafo vem da varredura do sistema."
    acao = ["sync"] if BANCO.is_file() else ["init", "-y"]
    try:
        r = subprocess.run(base + acao, cwd=config.RAIZ, capture_output=True, text=True, timeout=600,
                           env={**__import__("os").environ, "CODEGRAPH_TELEMETRY": "0"})
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"O CodeGraph não respondeu: {e}"
    if r.returncode != 0:
        return False, (r.stderr or r.stdout).strip()[-400:] or "O CodeGraph falhou."
    _cache["chave"] = None
    return True, "Grafo atualizado."
