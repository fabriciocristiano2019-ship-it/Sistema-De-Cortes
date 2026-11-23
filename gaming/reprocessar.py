"""Reprocessar um corte (owner, 23-nov-2026).

Next to Aprovar / Reprovar, "Reprocessar" redoes one clip from the original
video when it did not come out well, with a choice of framing:

    rosto      the streamer's face centred in the webcam card (default)
    inteira    the whole webcam in the card (least zoom, sharpest)
    tela_cheia the game on the whole screen, no webcam card

Runs as its own process (python -m gaming.reprocessar JOB INDEX MODO) so the
heavy models never load into the web server; progress goes to a small JSON
next to the clip that the API reads back. The previous files stay on disk;
the clip points to the new one and a fresh copy goes to the folder of new
videos.
"""
import glob
import json
import os
import subprocess
import sys
import time

MODOS = {"rosto": "Rosto centralizado", "inteira": "Webcam inteira", "tela_cheia": "Jogo em tela cheia"}


def pasta_saida():
    return os.environ.get("OUTPUT_DIR", "output")


def pasta_uploads():
    return os.environ.get("UPLOAD_DIR", "uploads")


def arquivo_status(job_dir, index):
    return os.path.join(job_dir, f".reprocessar_{index}.json")


def ler_status(job_dir, index):
    try:
        with open(arquivo_status(job_dir, index), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"estado": "nenhum"}


def gravar_status(job_dir, index, **dados):
    st = {**ler_status(job_dir, index), **dados, "atualizado": time.time()}
    tmp = arquivo_status(job_dir, index) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False)
    os.replace(tmp, arquivo_status(job_dir, index))
    return st


def fonte(job_id):
    """The original video of a job, or None once it aged out."""
    for f in glob.glob(os.path.join(pasta_uploads(), f"{glob.escape(job_id)}_*")):
        if not os.path.basename(f).startswith(("thumb_", "pending_")):
            return f
    meta = glob.glob(os.path.join(pasta_saida(), job_id, "*_metadata.json"))
    if meta:
        try:
            nome = json.load(open(meta[0], encoding="utf-8")).get("source_video")
        except (OSError, ValueError):
            nome = None
        if nome:
            p = os.path.join(pasta_saida(), job_id, os.path.basename(nome))
            if os.path.exists(p):
                return p
    return None


def _cortar(origem, inicio, fim, destino):
    """Near-lossless cut: it is re-encoded three more times downstream."""
    from ffmpeg_utils import QUALITY_FAST, audio_encode_args, video_encode_args
    args = list(video_encode_args(QUALITY_FAST))
    if "-crf" in args:
        args[args.index("-crf") + 1] = "12"
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(inicio), "-to", str(fim), "-i", origem,
                        *args, *audio_encode_args(), destino], capture_output=True, text=True, timeout=1800)
    if r.returncode != 0 or not os.path.exists(destino):
        raise RuntimeError("não consegui recortar o trecho do vídeo original")


def executar(job_id, index, modo):
    job_dir = os.path.join(pasta_saida(), job_id)
    metas = glob.glob(os.path.join(job_dir, "*_metadata.json"))
    if not metas:
        raise RuntimeError("corte não encontrado")
    with open(metas[0], "r", encoding="utf-8") as f:
        dados = json.load(f)
    clips = dados.get("shorts") or []
    if not 0 <= index < len(clips):
        raise RuntimeError("corte não encontrado")
    clip = clips[index]
    origem = fonte(job_id)
    if not origem:
        raise RuntimeError("o vídeo original já foi apagado deste computador")
    inicio, fim = float(clip.get("start") or 0), float(clip.get("end") or 0)
    base = os.path.basename(metas[0]).replace("_metadata.json", "")
    limpo = os.path.join(job_dir, f"{base}_clip_{index + 1}.mp4")
    temp = os.path.join(job_dir, f"temp_reprocessar_{index}.mp4")
    temp_limpo = os.path.join(job_dir, f"temp_reprocessar_{index}_limpo.mp4")

    from gaming import entrega, montagem
    try:
        gravar_status(job_dir, index, etapa="Recortando o trecho do vídeo original")
        _cortar(origem, inicio, fim, temp)

        cam = None
        if modo != "tela_cheia":
            gravar_status(job_dir, index, etapa="Procurando a webcam")
            import camera_inset
            cam = camera_inset.detect(origem, samples=8)
            if not cam:
                print("   ⚠️ Webcam não encontrada: corte em tela cheia.")
        gravar_status(job_dir, index, etapa="Montando o vídeo em pé")
        if not montagem.render(temp, temp_limpo, cam=cam, modo_cam="inteira" if modo == "inteira" else "rosto"):
            raise RuntimeError("a montagem do vídeo falhou")
        os.replace(temp_limpo, limpo)
        if os.path.exists(montagem.lado(temp_limpo)):
            os.replace(montagem.lado(temp_limpo), montagem.lado(limpo))

        import main as m
        gravar_status(job_dir, index, etapa="Abertura animada")
        entrega_arq = limpo
        com_gancho = m.auto_hook_clip(limpo, clip)
        if com_gancho:
            entrega_arq, clip["auto_hook"] = com_gancho
        gravar_status(job_dir, index, etapa="Legendas")
        legendado = m.auto_caption_clip(entrega_arq, dados.get("transcript") or {}, inicio, fim)
        final = legendado or entrega_arq

        clip["video_url"] = f"/videos/{job_id}/{os.path.basename(final)}"
        clip["reprocessado"] = {"modo": modo, "em": time.time()}
        clip.pop("approved", None)                 # a new version goes back to review
        tmp = metas[0] + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
        os.replace(tmp, metas[0])

        na_pasta = entrega.entregar(final, clip, index)
        if na_pasta:
            print(f"   📁 Na pasta de vídeos novos: {os.path.relpath(na_pasta, entrega.pasta())}")
        return final
    finally:
        for p in (temp, temp_limpo):
            if os.path.exists(p):
                os.remove(p)


def main(argv):
    job_id, index, modo = argv[1], int(argv[2]), argv[3]
    job_dir = os.path.join(pasta_saida(), job_id)
    if modo not in MODOS:
        modo = "rosto"
    gravar_status(job_dir, index, estado="rodando", modo=modo, inicio=time.time(), erro=None)
    try:
        final = executar(job_id, index, modo)
        gravar_status(job_dir, index, estado="pronto", etapa="Pronto", fim=time.time(),
                      video_url=f"/videos/{job_id}/{os.path.basename(final)}")
        return 0
    except Exception as e:  # noqa: BLE001 - reported to the panel, never crashes silently
        gravar_status(job_dir, index, estado="erro", erro=str(e) or type(e).__name__, fim=time.time())
        print(f"   ⚠️ Reprocessar falhou: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
