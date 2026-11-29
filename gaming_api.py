"""Gaming Edition REST API (mounted by app.py).

Routes (all JSON unless noted):
  GET    /api/gaming/meta                       categories, moments, layouts, durations
  GET    /api/games                             library + per-game stats (computed from disk)
  POST   /api/games                             create a custom game
  PUT    /api/games/{id}                        edit name/category/aliases/preferences
  DELETE /api/games/{id}                        remove (produced clips stay)
  POST   /api/games/{id}/cover                  multipart image -> cover (validated, re-encoded)
  POST   /api/gaming/identify                   guess the game from a file name
  GET    /api/gaming/dashboard                  totals, per game/category/moment, recent jobs
  GET    /api/gaming/clips                      every clip of every gaming job (video library)
  PATCH  /api/gaming/clips/{job_id}/{index}     edit title/description/hashtags, approve/reject
  POST   /api/gaming/clips/{job_id}/{index}/thumbnail   local thumbnail: best frame + title (free)
  GET    /api/gaming/publications               publication queue + history
  POST   /api/gaming/publications               queue a clip (needs manual approval first)
  POST   /api/gaming/publications/{id}/approve  410: automatic posting was removed (owner, 21-nov-2026)
  GET    /api/gaming/prontos                    the folder of new videos (gaming/entrega.py)
  POST   /api/gaming/prontos/visto              mark every clip there as seen
  GET    /api/gaming/prontos/arquivo?caminho=   download one clip or its .txt
  GET    /api/gaming/prontos/novos.zip          zip of the new clips
  DELETE /api/gaming/publications/{id}          cancel a queued publication
  GET    /api/gaming/pipeline/{job_id}          per-agent state of a job (Sede Virtual)
  GET    /api/gaming/queue                      jobs running / waiting right now
  POST   /api/gaming/selftest                   real toolchain check ("Executar Teste Completo")
  GET    /api/gaming/system                     versions, limits, disk
  GET    /api/gaming/metrics                    views / likes from published posts

Nothing is posted automatically: each finished clip is copied, with a .txt
of its title, description and hashtags, to the folder of new videos and the
owner posts it by hand.
"""
import asyncio
import glob
from datetime import datetime
import io
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from typing import Annotated, List, Optional

import httpx
from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from gaming import backup, entrega, library, pipeline, profiles
import youtube_canais
from gaming.pipeline import TimedLogs  # noqa: F401  (re-exported for app.py)
from gaming.moments import fmt_ts

router = APIRouter()
_STATE = {"output_dir": None, "jobs": None, "app": None}
_PUB_LOCK = threading.Lock()
SEM_POSTAGEM = "A postagem automática foi removida. Os cortes prontos ficam na pasta de vídeos novos."

LAYOUTS = {
    # One format since 19-nov-2026 (owner): the Shorts model of gaming/montagem.py.
    # Webcam found (or drawn) -> neon card on top, game full screen below;
    # no webcam -> the game fills the screen. Old values stay accepted.
    "auto": {"label": "Shorts (tela cheia)", "strategy": None},
    "webcam": {"label": "Shorts com webcam em cima", "strategy": "PRO_CAM"},
    "full": {"label": "Shorts (tela cheia)", "strategy": None},
    "vertical": {"label": "Shorts (tela cheia)", "strategy": None},
}
DURATIONS = [15, 30, 45, 60]
ENGINES = {"local": "Local (gratuito)", "auto": "Automático (Gemini se houver chave)",
           "gemini": "Gemini (exige chave; pode ter custo)"}


def init(app, output_dir, jobs):
    _STATE.update(app=app, output_dir=output_dir, jobs=jobs)
    app.include_router(router)


def _out():
    return _STATE["output_dir"]


# --------------------------------------------------------------------------- #
# /api/process helpers (imported by app.py)
# --------------------------------------------------------------------------- #
def parse_gaming(raw):
    """Validate the `gaming` field of /api/process. Returns a normalised dict or None."""
    if raw in (None, "", "null"):
        return None
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raise HTTPException(status_code=400, detail="Campo 'gaming' não é um JSON válido")
    if not isinstance(raw, dict):
        raise HTTPException(status_code=400, detail="Campo 'gaming' deve ser um objeto")
    engine = str(raw.get("engine") or "auto").lower()
    if engine not in ENGINES:
        raise HTTPException(status_code=400, detail=f"engine inválido: {engine}")
    layout = str(raw.get("layout") or "auto").lower()
    if layout not in LAYOUTS:
        raise HTTPException(status_code=400, detail=f"layout inválido: {layout}")
    try:
        # Only a missing value takes the default: an explicit 0 is a mistake to
        # report, not something to replace quietly.
        clip_seconds = float(raw["clip_seconds"] if raw.get("clip_seconds") is not None else 30)
        max_clips = int(raw["max_clips"] if raw.get("max_clips") is not None else 8)
        min_score = float(raw.get("min_score") if raw.get("min_score") is not None else 30)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="clip_seconds/max_clips/min_score inválidos")
    if not 5 <= clip_seconds <= 180:
        raise HTTPException(status_code=400, detail="Duração do corte deve ficar entre 5 e 180 s")
    if not 1 <= max_clips <= 30:
        raise HTTPException(status_code=400, detail="Quantidade de cortes deve ficar entre 1 e 30")
    if not 0 <= min_score <= 100:
        raise HTTPException(status_code=400, detail="Pontuação mínima deve ficar entre 0 e 100")
    moments = [m for m in (raw.get("moments") or []) if m in profiles.MOMENTS]

    game_id = raw.get("game_id") or "auto"
    game = {"id": "auto"}
    if game_id != "auto":
        g = library.get(_out(), game_id)
        if not g:
            raise HTTPException(status_code=404, detail="Jogo não encontrado na biblioteca")
        game = {"id": g["id"], "name": g["name"], "category": g["category"]}
    fallback_category = raw.get("category") if raw.get("category") in profiles.CATEGORIES else "other"
    inset_box = raw.get("inset_box")
    if inset_box is not None:
        try:
            vals = [float(v) for v in inset_box]
            assert len(vals) == 4 and all(0 <= v <= 1 for v in vals)
            inset_box = ",".join(f"{v:.4f}" for v in vals)
        except Exception:
            raise HTTPException(status_code=400, detail="inset_box deve ser [x, y, largura, altura] em frações 0-1")
    return {
        "engine": engine, "layout": layout, "game": game,
        "fallback_category": fallback_category,
        "fallback_name": str(raw.get("game_name") or "Gameplay")[:80],
        "settings": {"clip_seconds": clip_seconds, "max_clips": max_clips,
                     "min_score": min_score, "moments": moments,
                     # True = always deliver max_clips when the video is long enough.
                     "fill": raw.get("fill") is True},
        # Punch-in zoom is off for gameplay (owner, 18-nov-2026: it pushed into
        # the character's face and looked stretched). Kept as an explicit opt-in.
        "zoom": raw.get("zoom") is True and os.environ.get("GAMING_ALLOW_ZOOM") == "1",
        "inset_box": inset_box,
        # Video found in "Buscar canais": who to credit on every clip.
        "credito": youtube_canais.limpar_credito(raw.get("credito")),
    }


async def gaming_from_request(request: Request, form_value):
    raw = form_value
    if raw is None and request.headers.get("content-type", "").startswith("application/json"):
        try:
            raw = (await request.json()).get("gaming")
        except Exception:
            raw = None
    return parse_gaming(raw)


def write_job_config(job_dir, req, source_name):
    cfg = {
        "engine": req["engine"], "game": req["game"], "settings": req["settings"],
        "library_dir": _out(), "source_name": os.path.basename(str(source_name or "")),
        "fallback_category": req["fallback_category"], "fallback_name": req["fallback_name"],
        "layout": req["layout"], "credito": req.get("credito"),
    }
    path = os.path.join(job_dir, "gaming_job.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    return path


def job_env(req):
    env = {}
    strategy = LAYOUTS[req["layout"]]["strategy"]
    if strategy:
        env["FORCE_STRATEGY"] = strategy
        env["AUTO_LAYOUT"] = "0"   # an explicit layout replaces the Gemini picker
    else:
        # The generic picker is tuned for talking heads; gameplay "auto" is
        # decided in main.gaming_auto_layout (webcam -> B, else A), for free.
        env["AUTO_LAYOUT"] = "0"
    if req.get("inset_box"):
        env["INSET_BOX"] = req["inset_box"]
    if req.get("zoom"):
        env["PUNCH_IN"] = "1"
    # Whisper language: gameplay commentary here is mostly PT-BR; auto-detect
    # still runs when the env leaves it unset.
    return env


# --------------------------------------------------------------------------- #
# Library
# --------------------------------------------------------------------------- #
_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _check_id(value, what="job_id"):
    """Ids reach the filesystem (job folders): letters, digits, - and _ only."""
    if not isinstance(value, str) or not _ID_RE.fullmatch(value):
        raise HTTPException(status_code=400, detail=f"{what} inválido")
    return value


Texto = lambda n: Field(default=None, max_length=n)


class GameIn(BaseModel):
    name: Optional[str] = Texto(80)
    category: Optional[str] = Texto(40)
    aliases: Optional[List[str]] = Field(default=None, max_length=20)
    preferences: Optional[dict] = None


def _with_stats(games):
    st = library.stats(_out())
    out = []
    for g in games:
        s = st.get(g["id"], {"videos": 0, "clips": 0, "history": []})
        cover = None
        if g.get("cover"):
            cover = f"/videos/gaming/covers/{g['cover']}?v={int(g.get('cover_updated', 0))}"
        out.append({**g, "cover_url": cover,
                    "category_label": profiles.category(g["category"])["label"],
                    "videos": s["videos"], "clips": s["clips"], "history": s["history"][:20]})
    return out


@router.get("/api/gaming/meta")
async def gaming_meta():
    return {
        "categories": profiles.category_list(),
        "moments": profiles.moment_list(),
        "layouts": [{"id": "auto", "label": LAYOUTS["auto"]["label"]}],   # one format (owner)
        "durations": DURATIONS,
        "engines": [{"id": k, "label": v} for k, v in ENGINES.items()],
        "gemini_configured": bool(os.environ.get("GEMINI_API_KEY")),
        "postagem": False,          # automatic posting removed (owner, 21-nov-2026)
        "defaults": library.DEFAULT_PREFS,
        "agents": pipeline.TODOS,
    }


@router.get("/api/games")
async def list_games():
    return {"games": _with_stats(library.load(_out()))}


@router.post("/api/games")
async def create_game(body: GameIn):
    try:
        g = library.create(_out(), body.model_dump(exclude_none=True))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _with_stats([g])[0]


@router.put("/api/games/{game_id}")
async def update_game(game_id: str, body: GameIn):
    _check_id(game_id, "game_id")
    data = body.model_dump(exclude_none=True)
    if "name" in data and not data["name"].strip():
        raise HTTPException(status_code=400, detail="nome do jogo é obrigatório")
    g = library.update(_out(), game_id, data)
    if not g:
        raise HTTPException(status_code=404, detail="Jogo não encontrado")
    return _with_stats([g])[0]


@router.delete("/api/games/{game_id}")
async def delete_game(game_id: str):
    _check_id(game_id, "game_id")
    if not library.delete(_out(), game_id):
        raise HTTPException(status_code=404, detail="Jogo não encontrado")
    return {"ok": True}


MAX_COVER_BYTES = 8 * 1024 * 1024


@router.post("/api/games/{game_id}/cover")
async def upload_cover(game_id: str, file: UploadFile = File(...)):
    _check_id(game_id, "game_id")
    if not library.get(_out(), game_id):
        raise HTTPException(status_code=404, detail="Jogo não encontrado")
    data = await file.read(MAX_COVER_BYTES + 1)
    if len(data) > MAX_COVER_BYTES:
        raise HTTPException(status_code=413, detail="Imagem acima de 8 MB")
    # Decode and re-encode: the stored file is always a clean JPEG produced by
    # Pillow, never the uploaded bytes (no polyglots, no SVG scripts).
    from PIL import Image, UnidentifiedImageError
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError):
        raise HTTPException(status_code=400, detail="Arquivo não é uma imagem válida")
    img = img.convert("RGB")
    img.thumbnail((600, 800))
    name = f"{game_id}.jpg"
    dst = os.path.join(_out(), "gaming", "covers", name)
    tmp = dst + ".tmp"
    img.save(tmp, "JPEG", quality=88)
    os.replace(tmp, dst)
    g = library.update(_out(), game_id, {"cover": name, "cover_updated": time.time()})
    return _with_stats([g])[0]


class IdentifyIn(BaseModel):
    filename: str = ""


@router.post("/api/gaming/identify")
async def identify(body: IdentifyIn):
    return library.identify(_out(), body.filename, None)


# --------------------------------------------------------------------------- #
# Clips: library, dashboard, edit/approve
# --------------------------------------------------------------------------- #
def _gaming_jobs():
    """Yield (job_id, metadata_path, data) for every finished gaming job on disk."""
    for meta in glob.glob(os.path.join(_out(), "*", "*_metadata.json")):
        try:
            with open(meta, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if data.get("gaming"):
            yield os.path.basename(os.path.dirname(meta)), meta, data


def _clip_url(job_id, meta_path, index, clip=None):
    base = os.path.basename(meta_path).replace("_metadata.json", "")
    job_dir = os.path.dirname(meta_path)
    # An edit (recut, captions, hook) records the file it produced in the metadata.
    url = (clip or {}).get("video_url") or ""
    if url.startswith(f"/videos/{job_id}/") and os.path.exists(os.path.join(job_dir, url.rsplit("/", 1)[-1])):
        return url
    # Prefer the delivered (captioned/hooked) file the pipeline announced.
    jobs = _STATE["jobs"] or {}
    j = jobs.get(job_id) or {}
    clips = ((j.get("result") or {}).get("clips") or [])
    if index < len(clips) and clips[index].get("video_url"):
        # Only when the file is really there: a cancelled job lists clips that
        # were never rendered, and a guessed name would be a dead link.
        from urllib.parse import unquote
        name = unquote(str(clips[index]["video_url"]).rsplit("/", 1)[-1])
        if os.path.exists(os.path.join(job_dir, name)):
            return clips[index]["video_url"]
    # The most finished copy wins: captioned, then hooked, then clean; the
    # newest only breaks ties (file dates are lost on a copy or restore).
    def acabamento(p):
        nome = os.path.basename(p)
        return (2 if nome.startswith("subtitled_") else 1 if nome.startswith("hooked_") else 0)
    cands = sorted(glob.glob(os.path.join(job_dir, f"*{base}_clip_{index + 1}.mp4")),
                   key=lambda p: (-acabamento(p), -os.path.getmtime(p)))
    cands = [c for c in cands if not os.path.basename(c).startswith("temp_")]
    if cands:
        return f"/videos/{job_id}/{os.path.basename(cands[0])}"
    return None


# --------------------------------------------------------------------------- #
# Keep every finished clip (owner, 19-nov-2026): approved or not, a clip stays
# in the video library so it can be posted again later. What ages out is only
# what rendering needed: the source video, the clean and hooked copies of each
# clip and the analysis frames - about two thirds of a job's disk.
# --------------------------------------------------------------------------- #
_MIDIA = (".mp4", ".mkv", ".webm", ".mov", ".m4a", ".m4v", ".wav", ".aac", ".mp3")
_ENXUTO = ".enxuto"


def tem_cortes(job_dir):
    """True for a finished gaming job: one whose clips belong to the library."""
    metas = glob.glob(os.path.join(job_dir, "*_metadata.json"))
    if not metas or not os.path.exists(os.path.join(job_dir, "gaming_job.json")):
        return False
    try:
        with open(metas[0], "r", encoding="utf-8") as f:
            return bool(json.load(f).get("shorts"))
    except (OSError, ValueError):
        return False


def enxugar_trabalho(job_dir):
    """Delete everything but the delivered file of each clip; returns bytes freed.

    The delivered file is the one the library plays (_clip_url). Small files
    (metadata, captions, layout sidecars) stay. Done once per job (marker).
    Editing an old clip again (recut, restyle captions) needs the clean copy,
    so that stops working after this; playing, downloading and posting don't.
    """
    from urllib.parse import unquote
    if os.path.exists(os.path.join(job_dir, _ENXUTO)) or not tem_cortes(job_dir):
        return 0
    meta = glob.glob(os.path.join(job_dir, "*_metadata.json"))[0]
    job_id = os.path.basename(os.path.normpath(job_dir))
    with open(meta, "r", encoding="utf-8") as f:
        shorts = json.load(f).get("shorts") or []
    manter = set()
    for i, clip in enumerate(shorts):
        url = _clip_url(job_id, meta, i, clip)
        if url:
            manter.add(unquote(url.rsplit("/", 1)[-1].split("?")[0]))
    if len(manter) < len(shorts):
        # A clip whose final file cannot be told apart: keep the whole job
        # rather than risk deleting the only copy.
        return 0
    livre = 0
    for nome in os.listdir(job_dir):
        p = os.path.join(job_dir, nome)
        if nome == ".quadros" and os.path.isdir(p):
            for raiz, _d, arqs in os.walk(p):
                livre += sum(os.path.getsize(os.path.join(raiz, a)) for a in arqs)
            shutil.rmtree(p, ignore_errors=True)
        elif os.path.isfile(p) and nome.lower().endswith(_MIDIA) and nome not in manter:
            livre += os.path.getsize(p)
            os.remove(p)
    with open(os.path.join(job_dir, _ENXUTO), "w") as f:
        f.write(str(int(time.time())))
    return livre


def _job_layout(job_dir):
    """Layout the job was submitted with (gaming_job.json), or None."""
    try:
        with open(os.path.join(job_dir, "gaming_job.json"), "r", encoding="utf-8") as f:
            return json.load(f).get("layout")
    except (OSError, ValueError):
        return None


# --------------------------------------------------------------------------- #
# Backup (gaming/backup.py): one .zip with every finished clip and the history,
# to take to a new codespace. The restore arrives in parts (Codespaces' port
# forwarding refuses a big file in one request), like a gameplay upload.
# --------------------------------------------------------------------------- #
_RESTAURACOES = {}
_RESTAURA_TTL = 6 * 3600
_RESTAURA_PARTE = 32 * 1024 * 1024


def _restauracao(rid):
    _check_id(rid, "id")
    r = _RESTAURACOES.get(rid)
    if not r or time.time() - r["criado"] > _RESTAURA_TTL:
        raise HTTPException(status_code=404, detail="Envio do backup expirado. Escolha o arquivo de novo.")
    return r


@router.get("/api/gaming/backup/resumo")
async def backup_resumo():
    return await asyncio.to_thread(backup.resumo, _out(), tem_cortes, _clip_url)


def _zip_e_marca():
    """The zip, then (only when the browser took all of it) the date of this
    backup: the panel reminds about clips made after the last full backup."""
    yield from backup.gerar_zip(_out(), tem_cortes, _clip_url)
    backup.marcar_feito(_out())


@router.get("/api/gaming/backup")
def backup_baixar():
    from fastapi.responses import StreamingResponse
    nome = f"backup-cortes-{datetime.now().strftime('%Y-%m-%d')}.zip"
    return StreamingResponse(_zip_e_marca(), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{nome}"',
                                      "Cache-Control": "no-store"})


@router.post("/api/gaming/backup/restauracao")
async def backup_restauracao_nova():
    pasta = os.path.join(_out(), "gaming", ".restaurar")
    os.makedirs(pasta, exist_ok=True)
    agora = time.time()
    for rid, r in list(_RESTAURACOES.items()):          # forget abandoned ones
        if agora - r["criado"] > _RESTAURA_TTL:
            _RESTAURACOES.pop(rid, None)
            try:
                os.remove(r["path"])
            except OSError:
                pass
    rid = uuid.uuid4().hex
    _RESTAURACOES[rid] = {"path": os.path.join(pasta, rid + ".zip"), "criado": agora}
    open(_RESTAURACOES[rid]["path"], "wb").close()
    return {"id": rid}


@router.put("/api/gaming/backup/restauracao/{rid}/parte")
async def backup_restauracao_parte(rid: str, request: Request, offset: int = 0):
    r = _restauracao(rid)
    atual = os.path.getsize(r["path"]) if os.path.exists(r["path"]) else 0
    corpo = await request.body()
    if not corpo or len(corpo) > _RESTAURA_PARTE:
        raise HTTPException(status_code=400, detail="Pedaço vazio ou grande demais.")
    if offset + len(corpo) <= atual:
        return {"bytes": atual, "repetido": True}
    if offset != atual:
        raise HTTPException(status_code=409, detail=f"Pedaço fora de ordem: esperado a partir do byte {atual}.")
    with open(r["path"], "ab") as f:
        f.write(corpo)
    return {"bytes": atual + len(corpo)}


@router.post("/api/gaming/backup/restauracao/{rid}/concluir")
async def backup_restauracao_concluir(rid: str):
    r = _restauracao(rid)
    try:
        return await asyncio.to_thread(backup.restaurar, _out(), r["path"])
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        _RESTAURACOES.pop(rid, None)
        try:
            os.remove(r["path"])
        except OSError:
            pass


@router.get("/api/gaming/clips")
async def all_clips(game_id: Optional[str] = None, status: Optional[str] = None):
    out = []
    for job_id, meta, data in _gaming_jobs():
        g = data["gaming"]
        if game_id and g.get("game_id") != game_id:
            continue
        layout = _job_layout(os.path.dirname(meta))
        source = library.display_source(job_id, data.get("source_video"))
        musicas = _musica_cache(os.path.dirname(meta))
        for i, c in enumerate(data.get("shorts") or []):
            st = {True: "aprovado", False: "rejeitado"}.get(c.get("approved"), "pendente")
            if status and st != status:
                continue
            out.append({**{k: v for k, v in c.items() if k != "words"},
                        # Recomputed on read: the editor's recut moves start/end.
                        "start_timecode": fmt_ts(c.get("start", 0)), "end_timecode": fmt_ts(c.get("end", 0)),
                        "job_id": job_id, "clip_index": i, "status": st,
                        "layout": layout, "source": source,
                        "video_url": _clip_url(job_id, meta, i, c),
                        "musica": _musica_valida(musicas, i, _clip_url(job_id, meta, i, c)),
                        "created_at": os.path.getmtime(meta)})
    out.sort(key=lambda c: (-c["created_at"], c["clip_index"]))
    return {"clips": out}


# Verificador de música (gaming/musica.py). Results live in a sidecar, not in
# the metadata: writing the metadata moves its date, and the panel orders jobs
# by it (the Sede would jump to another job just because a clip was checked).
def _musica_cache(job_dir):
    try:
        with open(os.path.join(job_dir, ".musica.json"), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _musica_valida(cache, index, url):
    item = cache.get(str(index))
    from urllib.parse import unquote
    if item and url and item.get("arquivo") == unquote(url.rsplit("/", 1)[-1].split("?")[0]):
        return {k: item[k] for k in ("porcentagem", "risco", "texto")}
    return None


@router.get("/api/gaming/clips/{job_id}/{index}/musica")
async def clip_musica(job_id: str, index: int):
    """Music under the delivered clip (cached per file: a new render re-checks)."""
    _check_id(job_id)
    metas = glob.glob(os.path.join(_out(), job_id, "*_metadata.json"))
    if not metas:
        raise HTTPException(status_code=404, detail="Trabalho não encontrado")
    job_dir = os.path.dirname(metas[0])
    with open(metas[0], "r", encoding="utf-8") as f:
        shorts = json.load(f).get("shorts") or []
    if not 0 <= index < len(shorts):
        raise HTTPException(status_code=404, detail="Corte não encontrado")
    url = _clip_url(job_id, metas[0], index, shorts[index])
    cache = _musica_cache(job_dir)
    pronto = _musica_valida(cache, index, url)
    if pronto:
        return pronto
    path = _clip_file(job_id, index)
    if not path:
        raise HTTPException(status_code=404, detail="O vídeo deste corte não foi encontrado no disco.")
    from gaming import musica
    res = await asyncio.to_thread(musica.analisar_arquivo, path)
    cache[str(index)] = {**res, "arquivo": os.path.basename(path)}
    tmp = os.path.join(job_dir, ".musica.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(job_dir, ".musica.json"))
    return res


@router.get("/api/gaming/dashboard")
async def dashboard():
    games = {g["id"]: g for g in library.load(_out())}
    totals = {"games": len(games), "videos": 0, "clips": 0, "approved": 0, "pending": 0,
              "rejected": 0, "seconds": 0.0, "external_api_jobs": 0}
    by_game, by_cat, by_moment, by_day, recent = {}, {}, {}, {}, []
    for job_id, meta, data in _gaming_jobs():
        g = data["gaming"]
        shorts = data.get("shorts") or []
        totals["videos"] += 1
        totals["clips"] += len(shorts)
        name = g.get("game_name") or "Sem jogo"
        by_game[name] = by_game.get(name, 0) + len(shorts)
        cat = profiles.category(g.get("category") or "other")["label"]
        by_cat[cat] = by_cat.get(cat, 0) + len(shorts)
        day = time.strftime("%Y-%m-%d", time.localtime(os.path.getmtime(meta)))
        by_day[day] = by_day.get(day, 0) + len(shorts)
        for c in shorts:
            m = c.get("moment_label") or "Outro"
            by_moment[m] = by_moment.get(m, 0) + 1
            totals["seconds"] += max(0.0, float(c.get("end", 0)) - float(c.get("start", 0)))
            if c.get("approved") is True:
                totals["approved"] += 1
            elif c.get("approved") is False:
                totals["rejected"] += 1
            else:
                totals["pending"] += 1
        if g.get("engine") == "gemini":
            totals["external_api_jobs"] += 1
        recent.append({"job_id": job_id, "game": name, "clips": len(shorts),
                       "engine": g.get("engine"), "created_at": os.path.getmtime(meta),
                       "source": library.display_source(job_id, data.get("source_video"))})
    recent.sort(key=lambda r: -r["created_at"])
    pubs = _load_pubs()
    totals["scheduled"] = sum(1 for p in pubs if p["status"] in ("aguardando_aprovacao", "agendado"))
    totals["published"] = sum(1 for p in pubs if p["status"] == "enviado")

    def top(d):
        return [{"label": k, "value": v} for k, v in sorted(d.items(), key=lambda kv: -kv[1])]
    jobs = _STATE["jobs"] or {}
    running = [{"job_id": k, "status": v.get("status")} for k, v in jobs.items()
               if v.get("status") in ("queued", "processing")]
    return {"totals": totals, "by_game": top(by_game), "by_category": top(by_cat),
            "by_moment": top(by_moment),
            "by_day": [{"label": k, "value": by_day[k]} for k in sorted(by_day)][-30:],
            "recent": recent[:10], "running": running}


class ClipPatch(BaseModel):
    approved: Optional[bool] = None
    video_title_for_youtube_short: Optional[str] = Texto(300)
    video_description_for_tiktok: Optional[str] = Texto(2200)
    video_description_for_instagram: Optional[str] = Texto(2200)
    description: Optional[str] = Texto(2200)
    hashtags: Optional[List[Annotated[str, Field(max_length=60)]]] = Field(default=None, max_length=30)
    moment_category: Optional[str] = Texto(40)


@router.patch("/api/gaming/clips/{job_id}/{index}")
async def patch_clip(job_id: str, index: int, body: ClipPatch):
    _check_id(job_id)
    metas = glob.glob(os.path.join(_out(), job_id, "*_metadata.json"))
    if not metas:
        raise HTTPException(status_code=404, detail="Trabalho não encontrado")
    meta = metas[0]
    with open(meta, "r", encoding="utf-8") as f:
        data = json.load(f)
    shorts = data.get("shorts") or []
    if not 0 <= index < len(shorts):
        raise HTTPException(status_code=404, detail="Corte não encontrado")
    patch = body.model_dump(exclude_unset=True)
    if "moment_category" in patch:
        if patch["moment_category"] not in profiles.MOMENTS:
            raise HTTPException(status_code=400, detail="Categoria de momento inválida")
        patch["moment_label"] = profiles.MOMENTS[patch["moment_category"]]["label"]
    for k in ("video_title_for_youtube_short", "description"):
        if k in patch and patch[k] is not None:
            patch[k] = patch[k][:300]
    shorts[index].update(patch)
    tmp = meta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, meta)
    # Keep the in-memory job result (what /api/status serves) in step.
    j = (_STATE["jobs"] or {}).get(job_id)
    if j and (j.get("result") or {}).get("clips") and index < len(j["result"]["clips"]):
        j["result"]["clips"][index].update(patch)
    return {**shorts[index], "job_id": job_id, "clip_index": index}


class ThumbIn(BaseModel):
    text: Optional[str] = Texto(90)


class ReprocessarIn(BaseModel):
    modo: str = Field(default="rosto", pattern=r"^(rosto|inteira|tela_cheia)$")


@router.post("/api/gaming/clips/{job_id}/{index}/reprocessar")
async def reprocessar_corte(job_id: str, index: int, body: ReprocessarIn):
    """Redo one clip from the original video (gaming/reprocessar.py), in the
    background; GET the same path for its progress."""
    import sys
    from gaming import reprocessar
    _check_id(job_id)
    if not 0 <= index <= 999:
        raise HTTPException(status_code=400, detail="Corte inválido")
    job_dir = os.path.join(_out(), job_id)
    if not glob.glob(os.path.join(job_dir, "*_metadata.json")):
        raise HTTPException(status_code=404, detail="Corte não encontrado")
    st = reprocessar.ler_status(job_dir, index)
    if st.get("estado") == "rodando" and time.time() - (st.get("atualizado") or 0) < 1800:
        raise HTTPException(status_code=409, detail="Este corte já está sendo reprocessado")
    env = {**os.environ, "OUTPUT_DIR": os.path.abspath(_out()), "UPLOAD_DIR": os.path.abspath("uploads"),
           "PYTHONUNBUFFERED": "1"}
    with _uploads_env(env):
        if not reprocessar.fonte(job_id):
            raise HTTPException(status_code=409, detail="O vídeo original deste corte já foi apagado; não dá para reprocessar.")
    reprocessar.gravar_status(job_dir, index, estado="rodando", modo=body.modo, etapa="Começando",
                              inicio=time.time(), erro=None)
    log = open(os.path.join(job_dir, f".reprocessar_{index}.log"), "a", encoding="utf-8")
    subprocess.Popen([sys.executable, "-m", "gaming.reprocessar", job_id, str(index), body.modo],
                     cwd=os.path.dirname(os.path.abspath(__file__)), env=env, stdout=log, stderr=subprocess.STDOUT,
                     start_new_session=True)
    log.close()
    return reprocessar.ler_status(job_dir, index)


@router.get("/api/gaming/clips/{job_id}/{index}/reprocessar")
async def reprocessar_status(job_id: str, index: int):
    from gaming import reprocessar
    _check_id(job_id)
    return reprocessar.ler_status(os.path.join(_out(), job_id), index)


class _uploads_env:
    """Point gaming.reprocessar's folder lookups at the server's folders."""
    def __init__(self, env):
        self.env, self.antes = env, {}

    def __enter__(self):
        for k in ("OUTPUT_DIR", "UPLOAD_DIR"):
            self.antes[k] = os.environ.get(k)
            os.environ[k] = self.env[k]

    def __exit__(self, *a):
        for k, v in self.antes.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _clean_clip_file(job_dir, base, index, fallback_url):
    """The clip without burned captions or hook (they would sit under the
    thumbnail text); else whatever file the clip currently serves."""
    name = f"{base}_clip_{index + 1}.mp4"
    plain = os.path.join(job_dir, name)
    if os.path.exists(plain):
        return plain
    if fallback_url:
        from urllib.parse import unquote
        cand = os.path.join(job_dir, unquote(fallback_url.rsplit("/", 1)[-1]))
        if os.path.exists(cand):
            return cand
    return None


@router.post("/api/gaming/clips/{job_id}/{index}/thumbnail")
def make_thumbnail(job_id: str, index: int, body: ThumbIn):
    """Local thumbnail (best frame + title). Free: no model, no API."""
    from gaming import thumbs
    _check_id(job_id)
    metas = glob.glob(os.path.join(_out(), job_id, "*_metadata.json"))
    if not metas:
        raise HTTPException(status_code=404, detail="Trabalho não encontrado")
    meta = metas[0]
    job_dir = os.path.dirname(meta)
    with open(meta, "r", encoding="utf-8") as f:
        data = json.load(f)
    shorts = data.get("shorts") or []
    if not 0 <= index < len(shorts):
        raise HTTPException(status_code=404, detail="Corte não encontrado")
    clip = shorts[index]
    base = os.path.basename(meta).replace("_metadata.json", "")
    src = _clean_clip_file(job_dir, base, index, _clip_url(job_id, meta, index, clip))
    if not src:
        raise HTTPException(status_code=409, detail="O vídeo deste corte ainda não foi renderizado.")
    text = (body.text or "").strip() or clip.get("viral_hook_text") or clip.get("video_title_for_youtube_short") or "Gameplay"
    at = float(clip.get("peak_time") or clip.get("start") or 0) - float(clip.get("start") or 0)
    name = f"thumb_{int(time.time())}_clip_{index + 1}.jpg"
    try:
        info = thumbs.make(src, os.path.join(job_dir, name), text, at, tag=clip.get("game_name"))
    except Exception as e:
        # Details (paths, library errors) go to the server log, not to the browser.
        print(f"[gaming] thumbnail falhou ({job_id}/{index}): {e!r}")
        raise HTTPException(status_code=500, detail="Não foi possível gerar a thumbnail. Veja o registro do servidor.")
    old = clip.get("thumbnail_url") or ""
    if old.startswith(f"/videos/{job_id}/thumb_"):
        try:
            os.remove(os.path.join(job_dir, old.rsplit("/", 1)[-1]))
        except OSError:
            pass
    clip["thumbnail_url"] = f"/videos/{job_id}/{name}"
    clip["thumbnail_text"] = text[:90]
    tmp = meta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, meta)
    return {"thumbnail_url": clip["thumbnail_url"], "text": clip["thumbnail_text"], **info}


# --------------------------------------------------------------------------- #
# Publication centre (approval queue -> Upload-Post)
# --------------------------------------------------------------------------- #
def _pubs_path():
    d = os.path.join(_out(), "gaming")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "publications.json")


def _load_pubs():
    try:
        with open(_pubs_path(), "r", encoding="utf-8") as f:
            return json.load(f).get("items", [])
    except (OSError, ValueError):
        return []


def _save_pubs(items):
    tmp = _pubs_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"items": items}, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _pubs_path())


class PubIn(BaseModel):
    job_id: str = Field(..., pattern=r"^[A-Za-z0-9_-]{1,64}$")
    clip_index: int = Field(..., ge=0, le=999)
    platforms: List[str] = Field(..., max_length=3)
    title: Optional[str] = Texto(100)
    description: Optional[str] = Texto(2200)
    user_id: Optional[str] = Field(default=None, max_length=80)   # Upload-Post profile name (self-host BYOK)
    scheduled_at: Optional[str] = Texto(40)   # ISO-8601; empty = publish on approval
    timezone: Optional[str] = Field(default="America/Sao_Paulo", max_length=64, pattern=r"^[A-Za-z_+\-/0-9]*$")


@router.get("/api/gaming/publications")
async def list_pubs():
    items = sorted(_load_pubs(), key=lambda p: -p["created_at"])
    return {"items": items, "postagem": False}


@router.post("/api/gaming/publications")
async def queue_pub(body: PubIn):
    if body.scheduled_at:
        try:
            datetime.fromisoformat(body.scheduled_at.replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(status_code=400, detail="Data de agendamento inválida")
    plats = [p for p in body.platforms if p in ("tiktok", "instagram", "youtube")]
    if not plats:
        raise HTTPException(status_code=400, detail="Escolha ao menos uma rede: tiktok, instagram, youtube")
    item = {"id": uuid.uuid4().hex[:12], "job_id": body.job_id, "clip_index": body.clip_index,
            "platforms": plats, "user_id": body.user_id or os.environ.get("UPLOAD_POST_USER") or None,
            "title": (body.title or "")[:100], "description": (body.description or "")[:2200],
            "scheduled_at": body.scheduled_at or None, "timezone": body.timezone or "America/Sao_Paulo",
            "status": "aguardando_aprovacao", "created_at": time.time(), "log": []}
    with _PUB_LOCK:
        items = _load_pubs()
        items.append(item)
        _save_pubs(items)
    return item


def _clip_file(job_id, index):
    """Local path of the clip file a publication refers to, or None."""
    from urllib.parse import unquote
    metas = glob.glob(os.path.join(_out(), job_id, "*_metadata.json"))
    if not metas:
        return None
    with open(metas[0], "r", encoding="utf-8") as f:
        shorts = json.load(f).get("shorts") or []
    if not 0 <= index < len(shorts):
        return None
    url = _clip_url(job_id, metas[0], index, shorts[index])
    if not url:
        return None
    path = os.path.join(os.path.dirname(metas[0]), unquote(url.rsplit("/", 1)[-1].split("?")[0]))
    return path if os.path.isfile(path) else None


@router.get("/api/gaming/gemini-chave")
async def gemini_chave_status():
    """Whether a Gemini key is set and where it came from (only its last 4 chars)."""
    import gemini_chave
    return gemini_chave.status()


@router.put("/api/gaming/gemini-chave")
async def gemini_chave_salvar(request: Request):
    import gemini_chave
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Envie {\"chave\": \"...\"}")
    try:
        return await asyncio.to_thread(gemini_chave.salvar, (body or {}).get("chave") if isinstance(body, dict) else None)
    except gemini_chave.ChaveErro as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/gaming/gemini-chave/testar")
async def gemini_chave_testar(request: Request):
    """Test a key (the one sent, else the saved one) by listing models: no quota used."""
    import gemini_chave
    try:
        body = await request.json()
    except Exception:
        body = {}
    chave = body.get("chave") if isinstance(body, dict) else None
    return await asyncio.to_thread(gemini_chave.testar, chave)


@router.delete("/api/gaming/gemini-chave")
async def gemini_chave_remover():
    import gemini_chave
    return await asyncio.to_thread(gemini_chave.remover)


# --------------------------------------------------------------------------- #
# Buscar canais (youtube_canais.py)
# --------------------------------------------------------------------------- #
@router.get("/api/gaming/youtube-chave")
async def yt_chave_status():
    return youtube_canais.status()


@router.put("/api/gaming/youtube-chave")
async def yt_chave_salvar(request: Request):
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Envie {\"chave\": \"...\"}")
    try:
        return await asyncio.to_thread(youtube_canais.salvar, (body or {}).get("chave") if isinstance(body, dict) else None)
    except youtube_canais.ChaveErro as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/gaming/youtube-chave/testar")
async def yt_chave_testar():
    return await asyncio.to_thread(youtube_canais.testar)


@router.delete("/api/gaming/youtube-chave")
async def yt_chave_remover():
    return await asyncio.to_thread(youtube_canais.remover)


class CanalIn(BaseModel):
    entrada: str = Field(max_length=300)
    prova_url: Optional[str] = Field(default="", max_length=500)
    prova_texto: Optional[str] = Field(default="", max_length=500)


class ProvaIn(BaseModel):
    prova_url: Optional[str] = Field(default=None, max_length=500)
    prova_texto: Optional[str] = Field(default=None, max_length=500)


@router.get("/api/gaming/canais")
async def canais_lista():
    return {"canais": youtube_canais.lista(_out()), "chave": youtube_canais.status()}


@router.post("/api/gaming/canais")
async def canais_adicionar(body: CanalIn):
    try:
        return await asyncio.to_thread(youtube_canais.adicionar, _out(), body.entrada, body.prova_url, body.prova_texto)
    except youtube_canais.BuscaErro as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.patch("/api/gaming/canais/{ident}")
async def canais_prova(ident: str, body: ProvaIn):
    _check_id(ident, "canal")
    try:
        c = youtube_canais.atualizar(_out(), ident, body.prova_url, body.prova_texto)
    except youtube_canais.BuscaErro as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not c:
        raise HTTPException(status_code=404, detail="Canal não está na lista")
    return c


@router.delete("/api/gaming/canais/{ident}")
async def canais_remover(ident: str):
    _check_id(ident, "canal")
    if not youtube_canais.remover_canal(_out(), ident):
        raise HTTPException(status_code=404, detail="Canal não está na lista")
    return {"ok": True}


@router.get("/api/gaming/buscar")
async def canais_buscar(q: str = "", modo: str = "todos"):
    if modo not in ("todos", "cc", "liberados", "lista"):
        raise HTTPException(status_code=400, detail="modo inválido")
    try:
        return {"resultados": await asyncio.to_thread(youtube_canais.buscar, _out(), q, modo)}
    except youtube_canais.BuscaErro as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/api/gaming/youtube-cookies")
async def yt_cookies_status():
    """Whether YouTube cookies exist (never their content)."""
    import youtube_cookies
    return youtube_cookies.status()


@router.put("/api/gaming/youtube-cookies")
async def yt_cookies_save(request: Request):
    import youtube_cookies
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Envie {\"cookies\": \"conteúdo do cookies.txt\"}")
    text = body.get("cookies") if isinstance(body, dict) else None
    if isinstance(text, str) and len(text) > youtube_cookies.MAX_BYTES:
        raise HTTPException(status_code=413, detail="Arquivo grande demais (máximo 1 MB).")
    try:
        return await asyncio.to_thread(youtube_cookies.save, text)
    except youtube_cookies.CookieError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/gaming/youtube-cookies")
async def yt_cookies_delete():
    import youtube_cookies
    return await asyncio.to_thread(youtube_cookies.remove)


@router.post("/api/gaming/publications/{pub_id}/approve")
async def approve_pub(pub_id: str):
    """Automatic posting was removed (owner, 21-nov-2026): finished clips go
    to the folder of new videos (gaming/entrega.py) and are posted by hand."""
    _check_id(pub_id, "pub_id")
    raise HTTPException(status_code=410, detail=SEM_POSTAGEM)


# --------------------------------------------------------------------------- #
# Pasta de vídeos novos (gaming/entrega.py)
# --------------------------------------------------------------------------- #
@router.get("/api/gaming/prontos")
async def prontos_lista():
    return await asyncio.to_thread(entrega.lista)


@router.post("/api/gaming/prontos/visto")
async def prontos_visto():
    return await asyncio.to_thread(entrega.marcar_visto)


@router.get("/api/gaming/prontos/arquivo")
async def prontos_arquivo(caminho: str):
    p = entrega.arquivo(caminho)
    if not p:
        raise HTTPException(status_code=404, detail="Arquivo não está na pasta de vídeos novos")
    from fastapi.responses import FileResponse
    tipo = "video/mp4" if p.endswith(".mp4") else "text/plain; charset=utf-8"
    return FileResponse(p, media_type=tipo, filename=os.path.basename(p))


@router.get("/api/gaming/prontos/novos.zip")
async def prontos_zip():
    import tempfile
    from fastapi.responses import FileResponse
    from starlette.background import BackgroundTask
    fd, tmp = tempfile.mkstemp(suffix=".zip")
    os.close(fd)
    n = await asyncio.to_thread(entrega.zip_novos, tmp)
    if not n:
        os.remove(tmp)
        raise HTTPException(status_code=404, detail="Nenhum vídeo novo na pasta")
    return FileResponse(tmp, media_type="application/zip", filename=f"videos-novos-{time.strftime('%Y-%m-%d')}.zip",
                        background=BackgroundTask(os.remove, tmp))


@router.delete("/api/gaming/publications/{pub_id}")
async def cancel_pub(pub_id: str):
    _check_id(pub_id, "pub_id")
    with _PUB_LOCK:
        items = _load_pubs()
        for p in items:
            if p["id"] == pub_id:
                if p["status"] == "enviado":
                    raise HTTPException(status_code=409, detail="Já enviado; cancele na própria rede social")
                p["status"] = "cancelado"
                p["log"].append({"at": time.time(), "status": "cancelado"})
                _save_pubs(items)
                return p
    raise HTTPException(status_code=404, detail="Publicação não encontrada")


# --------------------------------------------------------------------------- #
# System status (Configurações)
# --------------------------------------------------------------------------- #
def _dir_bytes(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


def codespace_info():
    """Links of this codespace, or None outside Codespaces. religar opens the
    codespace itself (VS Code in the browser): visiting it starts a stopped
    codespace, and the panel comes back on its own (postStartCommand)."""
    nome = (os.environ.get("CODESPACE_NAME") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9-]{1,100}", nome):
        return None
    dominio = (os.environ.get("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN") or "app.github.dev").strip()
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,100}", dominio):
        dominio = "app.github.dev"
    return {"nome": nome, "religar_url": f"https://{nome}.github.dev",
            "painel_url": f"https://{nome}-5173.{dominio}", "lista_url": "https://github.com/codespaces"}


@router.get("/api/gaming/vivo")
async def vivo():
    """Heartbeat the open panel polls: cheap on purpose (every 15 s). When it
    stops answering, the panel says the codespace went down and how to wake it."""
    return {"ok": True, "codespace": codespace_info()}


@router.get("/api/gaming/system")
async def system_status():
    import shutil
    import subprocess
    ffmpeg = None
    try:
        out = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, timeout=10)
        ffmpeg = out.stdout.splitlines()[0] if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        retention = int(os.environ.get("JOB_RETENTION_SECONDS", "86400"))
    except ValueError:
        retention = 86400
    usage = shutil.disk_usage(_out())
    return {
        "ffmpeg": ffmpeg,
        "whisper_model": os.environ.get("WHISPER_MODEL", "small"),
        "whisper_device": os.environ.get("WHISPER_DEVICE", "cpu"),
        "encoder": os.environ.get("FFMPEG_ENCODER", "x264"),
        "gemini_configured": bool(os.environ.get("GEMINI_API_KEY")),
        "upload_post_configured": bool(os.environ.get("UPLOAD_POST_API_KEY")),
        "retention_seconds": retention,
        "output_max_gb": int(os.environ.get("OUTPUT_MAX_GB", "25") or 0),
        "output_bytes": _dir_bytes(_out()),
        "disk_free_bytes": usage.free,
        "max_concurrent_jobs": int(os.environ.get("MAX_CONCURRENT_JOBS", "5") or 5),
        "games": len(library.load(_out())),
        **_queue_counts(),
    }


def _queue_counts():
    jobs = _STATE["jobs"] or {}
    # The newest job still running (else queued): lets a second device, or a
    # browser whose storage was cleared, follow the work started elsewhere.
    current = None
    for status in ("queued", "processing"):
        for jid, j in jobs.items():          # insertion order = creation order
            if j.get("status") == status:
                current = jid
    return {"jobs_active": sum(1 for j in jobs.values() if j.get("status") == "processing"),
            "jobs_queued": sum(1 for j in jobs.values() if j.get("status") == "queued"),
            "current_job": current}


@router.get("/api/gaming/queue")
async def queue_state():
    return _queue_counts()


# --------------------------------------------------------------------------- #
# Sede Virtual: per-agent state of a job, derived from its real log
# --------------------------------------------------------------------------- #
@router.get("/api/gaming/pipeline/{job_id}")
async def pipeline_state(job_id: str, request: Request):
    # Through /api/status in process: same ownership check, same disk fallback
    # for a job this instance no longer holds in memory.
    headers = {k: v for k, v in request.headers.items() if k.lower() in ("authorization", "x-api-key", "cookie")}
    transport = httpx.ASGITransport(app=_STATE["app"])
    async with httpx.AsyncClient(transport=transport, base_url="http://internal", timeout=30) as c:
        r = await c.get(f"/api/status/{job_id}", headers=headers)
    if r.status_code != 200:
        raise HTTPException(status_code=r.status_code, detail="Trabalho não encontrado.")
    st = r.json()
    logs = st.get("logs") or []
    held = ((_STATE["jobs"] or {}).get(job_id) or {}).get("logs")
    times = getattr(held, "times", None)
    if times is not None and len(times) != len(logs):
        times = None   # a filtered log view: positions no longer line up
    ready = len(((st.get("result") or {}).get("clips")) or [])
    snap = pipeline.snapshot(logs, st.get("status"), times, clips_ready=ready or None)
    snap.update(job_id=job_id, error=st.get("error"), log_lines=len(logs), **_queue_counts())
    _tempo_e_construcao(job_id, st, snap, times is not None)
    return snap


def _tempo_e_construcao(job_id, st, snap, tem_horarios):
    """Time left per stage and the clips as they are being built (progresso)."""
    from gaming import progresso
    if not _ID_RE.fullmatch(job_id or ""):
        return
    job_dir = os.path.join(_out(), job_id)
    try:
        with open(os.path.join(job_dir, "gaming_job.json"), encoding="utf-8") as f:
            settings = (json.load(f) or {}).get("settings") or {}
    except (OSError, ValueError):
        settings = {}
    console = snap.get("console") or []
    status = st.get("status")
    try:
        if status == "completed" and tem_horarios:
            progresso.registrar(_out(), job_id, console)      # this machine's pace, once per job
        if tem_horarios:
            rates = progresso.taxas(progresso.carregar(_out()).get("historico"))
            snap["tempo"] = progresso.estimar(time.time(), status, snap, console, settings, rates)
            if snap["tempo"].get("progresso") is not None and status in ("queued", "processing"):
                snap["progress"] = snap["tempo"]["progresso"]   # time-based: the stage-weighted bar overshot
        prontos = [int(c.get("clip_index", i)) + 1 for i, c in enumerate((st.get("result") or {}).get("clips") or [])]
        snap["construcao"] = progresso.construcao(job_dir, job_id, console, prontos)
        snap["fonte_s"] = progresso.ler_console(console).get("fonte_s")   # the mesa's timeline length
    except Exception as e:      # never break the room view over an estimate
        print(f"⚠️ progresso: {e}")


@router.get("/api/gaming/jobs/{job_id}/onda")
async def onda(job_id: str):
    """The source's real audio outline for the mesa de edição's timeline."""
    from gaming import onda as onda_mod
    from gaming import reprocessar
    _check_id(job_id)
    fonte = reprocessar.fonte(job_id)
    if not fonte:
        raise HTTPException(status_code=404, detail="Vídeo original não encontrado.")
    job_dir = os.path.join(_out(), job_id)
    os.makedirs(job_dir, exist_ok=True)
    try:
        return await asyncio.to_thread(onda_mod.calcular, fonte, os.path.join(job_dir, ".onda.json"))
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        raise HTTPException(status_code=500, detail=f"Não consegui ler o áudio: {e}")


@router.get("/api/gaming/jobs/{job_id}/quadro")
async def quadro(job_id: str, t: float = 0.0):
    """A 9:16 still of the source at second t: what a clip being cut looks like
    before its first file exists. Cached next to the job."""
    from fastapi.responses import FileResponse
    _check_id(job_id)
    if not (0 <= t <= 6 * 3600):
        raise HTTPException(status_code=400, detail="t inválido")
    up = "uploads"
    fonte = next((os.path.join(up, n) for n in sorted(os.listdir(up)) if n.startswith(job_id + "_")), None) \
        if os.path.isdir(up) else None
    if not fonte:
        raise HTTPException(status_code=404, detail="Vídeo original não encontrado.")
    pasta = os.path.join(_out(), job_id, ".quadros")
    os.makedirs(pasta, exist_ok=True)
    destino = os.path.join(pasta, f"{t:.1f}.jpg")
    if not os.path.exists(destino):
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", fonte, "-frames:v", "1",
               "-vf", "crop='min(iw,ih*9/16)':ih,scale=360:640", "-q:v", "5", destino]
        r = await asyncio.to_thread(subprocess.run, cmd, capture_output=True, timeout=30)
        if r.returncode != 0 or not os.path.exists(destino):
            raise HTTPException(status_code=500, detail="Não foi possível gerar a imagem.")
    return FileResponse(destino, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


_SELFTEST_LOCK = threading.Lock()


@router.post("/api/gaming/selftest")
def run_selftest():
    """Sync on purpose: FastAPI runs it in the threadpool, the event loop stays free."""
    if not _SELFTEST_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Um teste já está em execução.")
    try:
        report = pipeline.self_test(_out(), games_count=len(library.load(_out())))
    finally:
        _SELFTEST_LOCK.release()
    report["optional"] = [
        {"name": "Gemini (opcional)", "configured": bool(os.environ.get("GEMINI_API_KEY")),
         "detail": "Motor alternativo de análise. Exige chave do Google e pode gerar custo."},
        {"name": "Upload-Post (opcional)", "configured": bool(os.environ.get("UPLOAD_POST_API_KEY")),
         "detail": "Publicação e métricas. Serviço de terceiros; pode exigir plano pago."},
    ]
    return report


# --------------------------------------------------------------------------- #
# Social performance (views / likes), refreshed by the dashboard on a timer
# --------------------------------------------------------------------------- #
_METRIC_KEYS = {
    "views": ("views", "view_count", "impressions", "plays", "play_count", "video_views"),
    "likes": ("likes", "like_count", "digg_count", "favorites", "reactions"),
    "comments": ("comments", "comment_count"),
    "shares": ("shares", "share_count", "reposts"),
}


def _metric(row, name):
    m = row.get("post_metrics") or row.get("metrics") or row
    for key in _METRIC_KEYS[name]:
        v = m.get(key) if isinstance(m, dict) else None
        if v is not None:
            try:
                return float(v)
            except (TypeError, ValueError):
                return 0.0
    return 0.0


def aggregate_post_metrics(rows):
    """Totals, per-platform totals and the top posts from Upload-Post rows.

    The vendor's field names differ per platform (views / impressions / plays,
    likes / digg_count ...), so each metric reads the first key that exists.
    """
    totals = {k: 0 for k in _METRIC_KEYS}
    per = {}
    posts = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        vals = {k: _metric(row, k) for k in _METRIC_KEYS}
        plat = str(row.get("platform") or "outra").lower()
        p = per.setdefault(plat, {k: 0 for k in _METRIC_KEYS} | {"posts": 0})
        p["posts"] += 1
        for k, v in vals.items():
            totals[k] += v
            p[k] += v
        posts.append({
            "title": row.get("title") or row.get("caption") or row.get("youtube_title")
                     or row.get("tiktok_title") or "sem título",
            "platform": plat,
            "url": row.get("post_url") or row.get("url") or row.get("share_url"),
            "published_at": row.get("published_at") or row.get("created_at") or row.get("date"),
            **{k: round(v) for k, v in vals.items()},
        })
    posts.sort(key=lambda r: -r["views"])
    return {
        "totals": {k: round(v) for k, v in totals.items()} | {"posts": len(posts)},
        "per_platform": [{"platform": k, **{m: round(x) for m, x in v.items()}}
                         for k, v in sorted(per.items(), key=lambda kv: -kv[1]["views"])],
        "top_posts": posts[:8],
    }


@router.get("/api/gaming/metrics")
async def social_metrics(request: Request, user: Optional[str] = None, days: int = 30):
    has_key = bool(request.headers.get("x-upload-post-key") or os.environ.get("UPLOAD_POST_API_KEY"))
    profile = user or os.environ.get("UPLOAD_POST_USER")
    if not has_key or not profile:
        return {"configured": False,
                "reason": "Informe a chave e o perfil do Upload-Post em Configurações para ver visualizações e curtidas."}
    days = max(1, min(int(days), 365))
    since = time.strftime("%Y-%m-%d", time.gmtime(time.time() - days * 86400))
    headers = {k: v for k, v in request.headers.items()
               if k.lower() in ("x-upload-post-key", "authorization", "x-api-key", "cookie")}
    rows, cursor = [], None
    transport = httpx.ASGITransport(app=_STATE["app"])
    async with httpx.AsyncClient(transport=transport, base_url="http://internal", timeout=60) as c:
        for _ in range(5):
            params = {"user": profile, "since": since, "limit": 200}
            if cursor:
                params["cursor"] = cursor
            r = await c.get("/api/social/analytics/posts", params=params, headers=headers)
            if r.status_code >= 300:
                try:
                    detail = r.json().get("detail")
                except ValueError:
                    detail = r.text[:200]
                return {"configured": True, "error": f"Upload-Post respondeu {r.status_code}: {detail}",
                        "fetched_at": time.time()}
            data = r.json()
            rows += data.get("posts") or data.get("data") or data.get("items") or []
            cursor = data.get("next_cursor")
            if not cursor or not data.get("has_more"):
                break
    try:
        from gaming import aprendizado
        await asyncio.to_thread(aprendizado.atualizar, _out(), rows, _load_pubs(), _info_do_corte)
    except Exception as e:  # learning is a bonus: never break the numbers
        print(f"⚠️ Aprendizado não atualizado: {e}")
    return {"configured": True, "days": days, "fetched_at": time.time(), **aggregate_post_metrics(rows)}


def _info_do_corte(job_id, index):
    """Moment type of a clip, for the learning history."""
    if not job_id or not _ID_RE.fullmatch(str(job_id)):
        return None
    metas = glob.glob(os.path.join(_out(), job_id, "*_metadata.json"))
    if not metas:
        return None
    try:
        with open(metas[0], "r", encoding="utf-8") as f:
            shorts = json.load(f).get("shorts") or []
        c = shorts[index]
    except (OSError, ValueError, IndexError):
        return None
    m = c.get("moment_category")
    return {"moment": m, "label": c.get("moment_label") or profiles.MOMENTS.get(m, {}).get("label", m)} if m else None


@router.get("/api/gaming/aprendizado")
async def aprendizado_resumo():
    """What the channel's views taught so far: best moment types and posting time."""
    from gaming import aprendizado
    return aprendizado.resumo(_out())
