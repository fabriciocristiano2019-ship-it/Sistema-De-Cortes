"""O que acontece no PC de verdade: arquivo salvo pelo Bloco de Notas, PC desligado no meio, disco cheio, envio que falha."""
import asyncio
import os
import subprocess
import sys

import pytest

import iniciar
from backend import config, timeline
from backend.events import Barramento


@pytest.mark.parametrize("codificacao", ["utf-8", "utf-8-sig", "cp1252", "utf-16"])
def test_env_salvo_pelo_bloco_de_notas(tmp_path, monkeypatch, codificacao):
    monkeypatch.delenv("TESTE_CHAVE", raising=False)
    arq = tmp_path / ".env"
    arq.write_bytes("TESTE_CHAVE=abc\n# opção\n".encode(codificacao))
    try:
        assert config.carregar_env(arq) == {"TESTE_CHAVE": "abc"}
    finally:
        os.environ.pop("TESTE_CHAVE", None)


@pytest.mark.parametrize("conteudo", [b'{"nome":', b"\0" * 40, b"[]", b""])
def test_project_json_estragado_nao_impede_de_abrir(tmp_path, conteudo):
    arq = tmp_path / "project.json"
    arq.write_bytes(conteudo)
    assert timeline.carregar_projeto(arq)["entrada"] == "input/video.mp4"


def test_historico_de_eventos_estragado_nao_impede_de_abrir(tmp_path):
    arq = tmp_path / "events.jsonl"
    arq.write_bytes(b'{"id": 4, "tipo": "log"}\n\xe3\xff{"id"')
    b = Barramento()
    b.abrir_arquivo(arq)
    assert b.ultimo_id == 4


def test_troca_insiste_quando_o_windows_segura_o_arquivo(tmp_path, monkeypatch):
    novo, velho = tmp_path / "a", tmp_path / "b"
    novo.write_text("novo")
    velho.write_text("velho")
    real, vezes = os.replace, []

    def ocupado(a, b):
        vezes.append(1)
        if len(vezes) < 3:
            raise PermissionError(5, "em uso")
        real(a, b)

    monkeypatch.setattr(os, "replace", ocupado)
    config.trocar(novo, velho)
    assert velho.read_text() == "novo" and len(vezes) == 3


@pytest.fixture
def entrada(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from backend import server
    from backend.sessao import SESSAO
    monkeypatch.setattr(config, "INPUT", tmp_path / "input")
    monkeypatch.setattr(SESSAO, "rodando", lambda: False)
    return TestClient(server.criar_app()), tmp_path / "input", server


def test_sem_espaco_no_disco_avisa_antes_de_copiar(entrada, monkeypatch):
    cliente, pasta, server = entrada
    monkeypatch.setattr(server.shutil, "disk_usage", lambda _p: type("D", (), {"free": 100})())
    r = cliente.put("/api/enviar?tipo=video&nome=a.mp4", content=b"abc")
    assert r.status_code == 507 and "espaço" in r.json()["detail"]
    assert not list(pasta.iterdir())


def test_envio_interrompido_nao_deixa_sobra(entrada):
    from starlette.requests import ClientDisconnect
    cliente, pasta, _ = entrada
    partes = [{"type": "http.request", "body": b"x" * 1000, "more_body": True}, {"type": "http.disconnect"}]

    async def receber():
        return partes.pop(0) if partes else {"type": "http.disconnect"}

    async def mandar(_m):
        pass

    escopo = {"type": "http", "method": "PUT", "path": "/api/enviar", "raw_path": b"/api/enviar", "root_path": "", "scheme": "http",
              "query_string": b"tipo=video&nome=a.mp4", "headers": [(b"host", b"localhost")], "http_version": "1.1",
              "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 3010)}
    try:
        asyncio.run(cliente.app(escopo, receber, mandar))
    except (ClientDisconnect, RuntimeError):
        pass
    assert pasta.exists() and not list(pasta.iterdir())


def test_terminal_sem_unicode_nao_derruba_o_programa():
    codigo = ("import sys; from backend import __main__ as m\n"
              "try: m.main(['--help'])\nexcept SystemExit: pass\n"
              "m._imprimir({'tipo': 'etapa', 'estado': 'concluido', 'etapa': 'audio'})")
    r = subprocess.run([sys.executable, "-c", codigo], cwd=config.RAIZ, capture_output=True,
                       env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"})
    assert r.returncode == 0, r.stderr.decode("cp1252", "replace")


def test_python_novo_demais_procura_outro(monkeypatch):
    monkeypatch.setattr(iniciar.sys, "version_info", (3, 15, 0))
    monkeypatch.setattr(iniciar.shutil, "which", lambda c: c)
    monkeypatch.setattr(iniciar, "_responde", lambda *c: c[-1].endswith("3.13"))
    assert iniciar._python_que_serve()[-1].endswith("3.13")


def test_fim_da_rodada_nao_usa_o_nome_do_evento_da_tesoura():
    """Os dois se chamavam "cortes_fim": no fim dos cortes a tela apagava a linha do tempo e a duração ia a zero."""
    nomes = {}
    for arq in (config.RAIZ / "backend").rglob("*.py"):
        texto = arq.read_text(encoding="utf-8")
        for nome in ("cortes_fim", "cortes_prontos"):
            if f'ctx.ev("{nome}"' in texto:
                nomes.setdefault(nome, []).append(arq.name)
    assert nomes == {"cortes_fim": ["s2_roteiro.py"], "cortes_prontos": ["sessao.py"]}


def test_detector_de_rosto_abre_em_pasta_com_acento(tmp_path, monkeypatch):
    """No Windows o OpenCV não abre arquivo em pasta com acento; o detector não pode depender de ele abrir."""
    import shutil

    import cv2

    from backend import webcam
    pasta = tmp_path / "Usuários" / "Fabrício"
    pasta.mkdir(parents=True)
    shutil.copy(cv2.data.haarcascades + "haarcascade_frontalface_default.xml", pasta)
    monkeypatch.setattr(cv2.data, "haarcascades", str(pasta) + os.sep)
    original = cv2.CascadeClassifier
    monkeypatch.setattr(cv2, "CascadeClassifier", lambda *a: original() if not a else pytest.fail("abriu pelo OpenCV"))
    assert webcam._detector() is not None
    monkeypatch.setattr(cv2.data, "haarcascades", str(tmp_path / "nada") + os.sep)
    assert webcam._detector() is None
