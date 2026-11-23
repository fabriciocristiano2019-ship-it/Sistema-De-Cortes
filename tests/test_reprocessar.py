"""Reprocessar um corte + qualidade da webcam (owner, 23-nov-2026)."""
import json
import pathlib

import pytest

from gaming import montagem, reprocessar

RAIZ = pathlib.Path(__file__).resolve().parent.parent
SRC = RAIZ / "dashboard" / "src" / "gaming"


def test_status_file_round_trip(tmp_path):
    assert reprocessar.ler_status(str(tmp_path), 0) == {"estado": "nenhum"}
    reprocessar.gravar_status(str(tmp_path), 0, estado="rodando", etapa="Legendas")
    st = reprocessar.gravar_status(str(tmp_path), 0, etapa="Pronto", estado="pronto")
    assert st["estado"] == "pronto" and st["etapa"] == "Pronto" and st["atualizado"] > 0


def test_original_video_is_found_in_uploads_but_not_a_half_upload(tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "up"))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "out"))
    (tmp_path / "up").mkdir()
    (tmp_path / "up" / "pending_abc_x.mp4").write_bytes(b"1")
    assert reprocessar.fonte("abc") is None
    (tmp_path / "up" / "abc_GTA.mp4").write_bytes(b"1")
    assert reprocessar.fonte("abc").endswith("abc_GTA.mp4")


def test_api_validates_and_refuses_when_the_original_is_gone(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import gaming_api
    out = tmp_path / "output"
    (out / "job1").mkdir(parents=True)
    (out / "job1" / "x_metadata.json").write_text(json.dumps({"shorts": [{"start": 0, "end": 5}]}))
    monkeypatch.setitem(gaming_api._STATE, "output_dir", str(out))
    monkeypatch.chdir(tmp_path)
    app = FastAPI(); app.include_router(gaming_api.router)
    c = TestClient(app)
    assert c.post("/api/gaming/clips/job1/0/reprocessar", json={"modo": "zoom"}).status_code == 422
    assert c.post("/api/gaming/clips/../0/reprocessar", json={"modo": "rosto"}).status_code in (400, 404)
    assert c.post("/api/gaming/clips/nada/0/reprocessar", json={"modo": "rosto"}).status_code == 404
    r = c.post("/api/gaming/clips/job1/0/reprocessar", json={"modo": "inteira"})
    assert r.status_code == 409 and "apagado" in r.json()["detail"]
    assert c.get("/api/gaming/clips/job1/0/reprocessar").json() == {"estado": "nenhum"}


def test_webcam_card_quality_settings():
    assert montagem.ZOOM_MAX <= 1.6                                         # less zoom = sharper
    graph, _ = montagem.filtergraph(1920, 1080, cam=(1280, 676, 620, 396))
    assert "hqdn3d=" in graph and "flags=lanczos" in graph and "unsharp=5:5:0.8" in graph
    args = montagem._encode_alta()
    if "-crf" in args:
        assert args[args.index("-crf") + 1] == "16"
    assert montagem.MODOS_CAM == ("rosto", "inteira")
    s = (RAIZ / "main.py").read_text(encoding="utf-8")
    assert 'corte_args[corte_args.index("-crf") + 1] = "12"' in s             # near-lossless intermediate cut


def test_panel_has_reprocess_next_to_approve_and_reject():
    r = (SRC / "Reprocessar.jsx").read_text(encoding="utf-8")
    for t in ("Rosto centralizado", "Webcam inteira", "Jogo em tela cheia", "/reprocessar", "Reprocessando"):
        assert t in r
    assert "<Reprocessar" in (SRC / "SedePanels.jsx").read_text(encoding="utf-8")
    assert "<Reprocessar" in (SRC / "SectionsMedia.jsx").read_text(encoding="utf-8")
