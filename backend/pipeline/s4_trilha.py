"""Etapa 4 · VERONICA · Voz, trilha e ajustes.

Picks the soundtrack (the first file in input/music, or one composed on the
spot), measures how loud the voice is, plans the ducking (the music drops
whenever someone speaks) and prepares the little whoosh/pop effects.
"""
import json
import re
from pathlib import Path

from .. import config, efeitos, ffmpeg, sintese, timeline

AGENTE = "veronica"


def _pasta(rel):
    p = Path(rel)
    return p if p.is_absolute() else config.RAIZ / p


def medir_lufs(arquivo):
    """Integrated loudness (LUFS) of a file's audio, by FFmpeg's loudnorm analysis."""
    try:
        r = ffmpeg.rodar(["-i", arquivo, "-vn", "-af", "loudnorm=print_format=json", "-f", "null", "-"])
    except ffmpeg.FFmpegError:
        return None
    txt = r.stderr.decode("utf-8", "replace")
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", txt, re.S)
    if not m:
        return None
    try:
        return float(json.loads(m[-1])["input_i"])
    except (ValueError, KeyError):
        return None


def executar(ctx):
    tl, p = ctx.tl, ctx.projeto
    dur = tl["projeto"]["duracao"]
    ctx.cartao(AGENTE, "trilha", "Trilha e mixagem")
    ctx.tarefa(AGENTE, "Escolhendo a trilha")
    pasta = _pasta(p.get("pasta_musica") or "input/music")
    musicas = sorted(f for f in pasta.glob("*") if f.suffix.lower() in config.AUDIO_EXT) if pasta.exists() else []
    escolha = efeitos.config_trilha(p)
    musica = None
    tl["creditos"] = []
    if escolha.startswith("openverse"):
        termos = escolha.partition(":")[2].strip() or "lofi chill beat"
        ctx.tarefa(AGENTE, f"Buscando trilha aberta no Openverse: {termos}")
        try:
            musica, achada = efeitos.trilha_openverse(termos, ctx.pasta, duracao_min=min(30, dur))
            if musica:
                nome, gerada = achada["titulo"][:48], False
                tl["creditos"].append(achada["credito"])
                ctx.log(f"Trilha do Openverse: {achada['credito']}", "ok", AGENTE)
            else:
                ctx.log(f"Nada no Openverse para \"{termos}\".", "aviso", AGENTE)
        except Exception as e:  # noqa: BLE001 - offline or rate limited: compose one instead
            ctx.log(f"Openverse indisponível ({e}). Vou compor a trilha.", "aviso", AGENTE)
    if musica is not None:
        pass
    elif musicas and escolha != "gerada":
        musica, nome, gerada = musicas[0], musicas[0].stem.replace("-", " ").replace("_", " "), False
    else:
        ctx.tarefa(AGENTE, "Compondo uma trilha (90 BPM)")
        musica = ctx.caminho("trilha_gerada.wav")
        sintese.salvar_wav(musica, sintese.trilha(dur + 3))
        nome, gerada = "Trilha gerada · 90 BPM", True
    info = ffmpeg.info(musica)
    ctx.item(AGENTE, "trilha", id="musica", label=nome, detalhe=f"{info['duracao']:.0f} s" + (" · gerada" if gerada else ""))

    ctx.tarefa(AGENTE, "Desenhando a onda da trilha")
    m16 = ctx.caminho("musica16k.wav")
    ffmpeg.rodar(["-i", musica, "-t", f"{dur + 0.5:.2f}", "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", m16])
    sinal, _ = sintese.ler_wav_mono(m16)
    tl["ondas"]["musica"] = {"picos": sintese.picos(sinal, int(min(6000, max(400, dur * 25)))), "duracao": dur}
    ctx.ev("onda", AGENTE, faixa="musica", **tl["ondas"]["musica"])

    ctx.tarefa(AGENTE, "Medindo o volume da voz")
    lufs = medir_lufs(tl["fontes"]["principal"]["caminho"]) if tl["fontes"]["principal"]["tem_audio"] else None
    tl["audio"]["voz_lufs"] = lufs

    # music ducks under every stretch of speech (in output time)
    cortes = timeline.Cortes(tl["cortes"])
    fala = []
    for a, b in tl["transcricao"].get("regioes_fala") or []:
        oa, ob = cortes.para_saida_proximo(a), cortes.para_saida_proximo(b)
        if ob - oa > 0.05:
            fala.append([round(oa, 3), round(ob, 3)])
    tl["audio"]["ducking_trechos"] = fala

    ctx.tarefa(AGENTE, "Preparando os efeitos sonoros")
    sfx, origens = {}, set()
    for nome_sfx in efeitos.PEDIDOS:
        arq = ctx.caminho("sfx", f"{nome_sfx}.wav")
        origens.add(efeitos.gerar(nome_sfx, arq))
        sfx[nome_sfx] = str(arq)
        ctx.item(AGENTE, "trilha", id=f"sfx_{nome_sfx}", label=f"Efeito: {nome_sfx}", detalhe=", ".join(sorted(origens)))
    tl["fontes"]["sfx"] = sfx
    ctx.log("Efeitos sonoros: " + " + ".join(sorted(origens))
            + ("" if efeitos.tem_earshot() else " (instale o earshot para sons mais reais: requirements-audio.txt)") + ".",
            "ok", AGENTE)
    tl["fontes"]["musica"] = {"caminho": str(musica), "url": ctx.url(musica), "nome": nome, "duracao": info["duracao"],
                              "gerada": gerada}
    clipe = {"id": "m1", "tipo": "musica", "inicio": 0.0, "fim": round(dur, 3), "label": nome,
             "ganho_db": tl["audio"]["musica_db"], "midia": {"url": ctx.url(musica)}}
    ctx.clipe(AGENTE, "audio", clipe, de={"cartao": "trilha", "item": "musica"})
    ctx.ev("mixagem", AGENTE, voz_lufs=lufs, alvo_lufs=tl["audio"]["alvo_lufs"], ducking=fala,
           musica_db=tl["audio"]["musica_db"], voz_db=tl["audio"]["voz_db"])
    if lufs is not None:
        ctx.log(f"Voz medida em {lufs:.1f} LUFS; o render normaliza para {tl['audio']['alvo_lufs']:.0f} LUFS.", "ok", AGENTE)
    ctx.log(f"Trilha: {nome}. Ela abaixa sozinha em {len(fala)} trechos de fala.", "ok", AGENTE)
    ctx.cartao(AGENTE, "trilha", "Trilha e mixagem", estado="fechar")
    return f"{nome} · ducking em {len(fala)} falas"
