"""Modelo de linguagem opcional para a etapa do roteiro (títulos, assuntos, ênfases).

Escolhido no .env com LLM_PROVIDER = none | anthropic | gemini | openai | ollama.
Toda chamada pede JSON e todo uso tem uma reserva local (heurística), então o
sistema funciona igual sem nenhuma chave; o modelo só escreve títulos de
assunto melhores e escolhe melhor as palavras de ênfase.
"""
import json
import re
import urllib.parse
import urllib.request

from . import config


class LLMIndisponivel(RuntimeError):
    pass


def provedor():
    p = config.env("LLM_PROVIDER", "none").lower()
    return p if p in ("anthropic", "gemini", "openai", "ollama") else "none"


def descricao():
    p = provedor()
    if p == "none":
        return "heurística local (sem chave)"
    return f"{p} · {modelo(p)}"


def modelo(p=None):
    p = p or provedor()
    padrao = {"anthropic": "claude-opus-5-5", "gemini": "gemini-3.1-flash-lite",
              "openai": "gpt-5-mini", "ollama": "llama3.1"}.get(p, "")
    return config.env("LLM_MODEL", padrao)


def _json_do_texto(texto):
    texto = (texto or "").strip()
    m = re.search(r"\{.*\}|\[.*\]", texto, re.S)
    if not m:
        raise LLMIndisponivel("A resposta do modelo não trouxe JSON.")
    return json.loads(m.group(0))


def _post(url, corpo, cabecalhos, timeout=90):
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        raise LLMIndisponivel(f"Endereço do modelo inválido: {url[:80]}")
    req = urllib.request.Request(url, data=json.dumps(corpo).encode("utf-8"),
                                 headers={"Content-Type": "application/json", **cabecalhos})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # nosec B310 - http(s) conferido acima
        return json.loads(r.read().decode("utf-8"))


def _anthropic(sistema, pedido):
    try:
        import anthropic
    except ImportError as e:
        raise LLMIndisponivel("Instale o pacote anthropic (pip install anthropic).") from e
    client = anthropic.Anthropic()          # lê a ANTHROPIC_API_KEY ou um perfil do `ant auth login`
    resposta = client.beta.messages.create(
        model=modelo("anthropic"),
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low"},
        system=sistema,
        messages=[{"role": "user", "content": pedido}],
    )
    if resposta.stop_reason == "refusal":
        raise LLMIndisponivel("O modelo recusou o pedido.")
    texto = "".join(b.text for b in resposta.content if b.type == "text")
    return _json_do_texto(texto)


def _gemini(sistema, pedido):
    chave = config.env("GEMINI_API_KEY")
    if not chave:
        raise LLMIndisponivel("Falta GEMINI_API_KEY no .env.")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{modelo('gemini')}:generateContent?key={chave}"
    corpo = {"systemInstruction": {"parts": [{"text": sistema}]},
             "contents": [{"role": "user", "parts": [{"text": pedido}]}],
             "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4}}
    r = _post(url, corpo, {})
    partes = r["candidates"][0]["content"]["parts"]
    return _json_do_texto("".join(p.get("text", "") for p in partes))


def _openai(sistema, pedido):
    chave = config.env("OPENAI_API_KEY")
    if not chave:
        raise LLMIndisponivel("Falta OPENAI_API_KEY no .env.")
    base = config.env("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    corpo = {"model": modelo("openai"), "response_format": {"type": "json_object"},
             "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": pedido}]}
    r = _post(f"{base}/chat/completions", corpo, {"Authorization": f"Bearer {chave}"})
    return _json_do_texto(r["choices"][0]["message"]["content"])


def _ollama(sistema, pedido):
    base = config.env("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    corpo = {"model": modelo("ollama"), "format": "json", "stream": False,
             "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": pedido}]}
    r = _post(f"{base}/api/chat", corpo, {}, timeout=300)
    return _json_do_texto(r["message"]["content"])


def pedir_json(sistema, pedido):
    """Pede JSON ao modelo configurado. Levanta LLMIndisponivel quando não há modelo ou ele falha."""
    p = provedor()
    if p == "none":
        raise LLMIndisponivel("Nenhum modelo configurado (LLM_PROVIDER=none).")
    try:
        return {"anthropic": _anthropic, "gemini": _gemini, "openai": _openai, "ollama": _ollama}[p](sistema, pedido)
    except LLMIndisponivel:
        raise
    except Exception as e:  # noqa: BLE001 - rede, cota, JSON ruim: a heurística assume
        raise LLMIndisponivel(f"{p} falhou: {e}") from e
