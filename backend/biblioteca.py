"""Biblioteca: todos os vídeos prontos de output/, com o título e a legenda do post.

Lê cada .mp4 de output/ (nas pastas dos cortes e os soltos de versões antigas) e o .txt de
mesmo nome que o render escreveu (TÍTULO, DESCRIÇÃO, HASHTAGS). A aba Biblioteca da tela
mostra a lista para assistir, baixar e copiar o título e a legenda com um clique. O envio para o
GitHub (repositório privado do dono) fica em nuvem.py.
"""
import re
from datetime import datetime
from urllib.parse import quote

from . import config

SECOES = {"TÍTULO": "titulo", "DESCRIÇÃO": "descricao", "HASHTAGS": "hashtags",
          "DESCRIÇÃO INSTAGRAM (até 100 caracteres)": "instagram", "DESCRIÇÃO YOUTUBE (até 100 caracteres)": "youtube",
          "DESCRIÇÃO TIKTOK (até 100 caracteres)": "tiktok",
          "PARA COPIAR E COLAR": "texto", "CRÉDITOS DA TRILHA E DOS SONS (licenças abertas)": "creditos"}


def ler_texto(arq):
    """As partes do .txt de postagem: {titulo, descricao, hashtags, texto}."""
    try:
        linhas = arq.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return {}
    partes, atual = {}, None
    for linha in linhas:
        chave = SECOES.get(linha.strip())
        if chave:
            atual = chave
            partes[atual] = []
        elif atual:
            partes[atual].append(linha)
    return {k: "\n".join(v).strip() for k, v in partes.items()}


# Situação de cada vídeo na Biblioteca (abas Para revisar / Aprovados / Publicados). Fica num arquivo
# escondido em output/, para durar entre uma abertura e outra do programa; os vídeos não saem do lugar.
SITUACOES = ("revisar", "aprovado", "publicado")


def _arquivo_situacao():
    return config.OUTPUT / ".biblioteca.json"


def ler_situacoes():
    import json
    try:
        dados = json.loads(_arquivo_situacao().read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def marcar(chave, situacao):
    """Muda a situação de um vídeo (chave = caminho dentro de output/). Devolve a situação gravada."""
    import json
    if situacao not in SITUACOES:
        raise ValueError("Situação desconhecida.")
    alvo = (config.OUTPUT / str(chave or "")).resolve()
    raiz = config.OUTPUT.resolve()
    if not alvo.is_relative_to(raiz) or alvo.suffix.lower() != ".mp4" or not alvo.is_file():
        raise FileNotFoundError("Esse vídeo não existe mais em output/.")
    dados = ler_situacoes()
    rel = alvo.relative_to(raiz).as_posix()
    if situacao == "revisar":
        dados.pop(rel, None)
    else:
        dados[rel] = {"situacao": situacao, "quando": __import__("datetime").datetime.now().strftime("%d/%m/%Y %H:%M")}
    _arquivo_situacao().write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    return situacao


def listar():
    """Os vídeos prontos, do mais novo para o mais antigo."""
    raiz = config.OUTPUT
    if not raiz.exists():
        return []
    itens = []
    situacoes = ler_situacoes()
    for video in raiz.rglob("*.mp4"):
        if any(p.startswith(".") for p in video.relative_to(raiz).parts):
            continue
        try:
            st = video.stat()
        except OSError:
            continue
        info = ler_texto(video.with_suffix(".txt"))
        rel = video.relative_to(config.RAIZ).as_posix()
        pasta = video.parent.relative_to(raiz).as_posix()
        corte = re.match(r"Corte (\d+)", video.parent.name)
        itens.append({
            "nome": video.name,
            "url": "/media/" + quote(rel),
            "pasta": "" if pasta == "." else pasta,
            "grupo": "" if pasta == "." else pasta.split("/")[0],
            "corte": int(corte.group(1)) if corte else None,
            "tamanho_mb": round(st.st_size / 1e6, 1),
            "data": datetime.fromtimestamp(st.st_mtime).strftime("%d/%m/%Y %H:%M"),
            "quando": st.st_mtime,
            "titulo": info.get("titulo") or video.stem.replace("-", " ").replace("_", " "),
            "descricao": info.get("descricao", ""),
            "hashtags": info.get("hashtags", ""),
            "texto": info.get("texto", ""),
            "instagram": info.get("instagram", ""),
            "youtube": info.get("youtube", ""),
            "tiktok": info.get("tiktok", ""),
            "chave": video.relative_to(raiz).as_posix(),
            "situacao": situacoes.get(video.relative_to(raiz).as_posix(), {}).get("situacao", "revisar"),
            "marcado_em": situacoes.get(video.relative_to(raiz).as_posix(), {}).get("quando", ""),
        })
    itens.sort(key=lambda i: (-i["quando"], i["corte"] or 0))
    return itens


def pasta_segura(rel):
    """A pasta dentro de output/ (nunca fora dela), ou None."""
    alvo = (config.OUTPUT / str(rel or "")).resolve()
    raiz = config.OUTPUT.resolve()
    return alvo if alvo.is_dir() and (alvo == raiz or alvo.is_relative_to(raiz)) else None
