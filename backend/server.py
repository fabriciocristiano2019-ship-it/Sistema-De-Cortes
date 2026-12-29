"""O servidor web do sistema (http://localhost:3010).

* ``/``                    a página do sistema (web/)
* ``/api/eventos``         o fluxo da edição ao vivo (Server-Sent Events)
* ``/api/estado``          o projeto inteiro, para (re)desenhar a página
* ``/api/rodar|parar|render``  roda o pipeline / para / renderiza de novo
* ``/api/clipe``           edita um bloco da linha do tempo (pela página ou pelo
                           Claude Code: mande ``X-Agente: claude`` e o
                           sistema mostra o cursor do Claude fazendo a mudança)
* ``/media/...``           arquivos de input/, data/, output/ (com Range, para
                           a prévia poder pular no tempo)
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import agentes, biblioteca, config, efeitos, estilos, grafo, llm, nuvem, postagem, sonoplastia, tendencias, timeline
from .events import BUS
from .sessao import SESSAO

PASTAS_MIDIA = ("input", "data", "output", "web")
# O sistema só atende o navegador do próprio dono neste PC. "testserver" é o nome que o
# cliente de testes usa; não é um domínio real que alguém consiga apontar para esta máquina.
HOSTS_LOCAIS = {"localhost", "127.0.0.1", "::1", "testserver"}
METODOS_LEITURA = ("GET", "HEAD", "OPTIONS")


def _nome_do_host(valor):
    from urllib.parse import urlsplit
    try:
        return (urlsplit("//" + valor).hostname or "").lower()
    except ValueError:
        return "?"


def _bloqueio(request):
    """Por que este pedido deve ser recusado, ou None.

    * DNS rebinding: um site cujo nome aponta para 127.0.0.1 falaria conosco com o próprio Host.
    * CSRF: uma página de outro site consegue mandar POST para o localhost pelo navegador do
      dono; o navegador marca esse pedido com Origin / Sec-Fetch-Site, então tudo o que muda
      algo e vem de outro site é recusado.
    """
    host = request.headers.get("host")
    if host and _nome_do_host(host) not in HOSTS_LOCAIS:
        return "Acesso recusado: o sistema só atende este computador (localhost)."
    if request.method not in METODOS_LEITURA:
        origem = request.headers.get("origin")
        if origem and origem != "null" and _nome_do_host(origem.split("://", 1)[-1]) not in HOSTS_LOCAIS:
            return "Pedido de outro site recusado."
        if origem == "null" or request.headers.get("sec-fetch-site") == "cross-site":
            return "Pedido de outro site recusado."
    return None


def _resumo():
    s = SESSAO
    return {
        "projeto": s.projeto,
        "estado": s.estado if not s.rodando() else ("preparando" if s.estado == "preparando" else "rodando"),
        "erro": s.erro,
        "entrada_existe": s.entrada_existe(),
        "timeline": s.timeline_atual(),
        "ultimo_evento": BUS.ultimo_id,
        "cortes": s.cortes,
        "agentes": agentes.AGENTES,
        "etapas": agentes.ETAPAS,
        "faixas": [{"id": i, "label": l, "tipo": k, "cor": c} for i, l, k, c in timeline.FAIXAS],
        "estilos": estilos.para_web(),
        "ia": {"llm": llm.descricao(), "earshot": efeitos.tem_earshot(),
               "whisper": _tem_whisper()},
    }


def _tem_whisper():
    try:
        import faster_whisper  # noqa: F401
        return True
    except ImportError:
        return False


def criar_app():
    app = FastAPI(title="Sistema de Cortes", docs_url="/api/docs")
    app.state.iniciar_quando_abrir = None

    @app.middleware("http")
    async def so_deste_computador(request: Request, seguir):
        motivo = _bloqueio(request)
        if motivo:
            return JSONResponse({"detail": motivo}, status_code=403)
        resposta = await seguir(request)
        if request.url.path.startswith("/web/"):
            # sem isso o navegador seguia usando o .js antigo depois de atualizar o programa
            # (ex.: o botão Aprovar da Biblioteca não funcionava até apertar Ctrl+F5)
            resposta.headers["Cache-Control"] = "no-cache"
        return resposta
    app.mount("/web", StaticFiles(directory=config.WEB), name="web")

    @app.get("/")
    def pagina():
        return FileResponse(config.WEB / "index.html", headers={"Cache-Control": "no-store"})

    @app.get("/api/estado")
    def estado():
        return _resumo()

    @app.get("/api/eventos")
    async def eventos(request: Request, depois: int = 0):
        pedido = app.state.iniciar_quando_abrir
        if pedido and not SESSAO.rodando():
            app.state.iniciar_quando_abrir = None
            SESSAO.iniciar(pedido.get("etapas"), preparar_demo=pedido.get("demo", False))

        async def fluxo():
            ultimo = depois
            silencio = 0.0
            yield "retry: 1500\n\n"
            while True:
                if await request.is_disconnected():
                    break
                novos = BUS.depois_de(ultimo)
                if novos:
                    for ev in novos:
                        ultimo = ev["id"]
                        yield f"id: {ev['id']}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"
                    silencio = 0.0
                else:
                    await asyncio.sleep(0.08)
                    silencio += 0.08
                    if silencio > 12:
                        silencio = 0.0
                        yield ": ainda aqui\n\n"

        return StreamingResponse(fluxo(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    @app.get("/api/eventos/todos")
    def todos():
        return {"eventos": BUS.todos()}

    @app.post("/api/rodar")
    async def rodar(request: Request):
        corpo = await _json(request)
        if corpo.get("demo"):
            SESSAO.abrir_padrao(demo_mode=True)
        if isinstance(corpo.get("cortes"), dict) and not corpo.get("demo"):
            c = corpo["cortes"]
            try:
                n, dur = max(1, min(30, int(c.get("quantidade", 1)))), max(15.0, min(180.0, float(c.get("duracao", 45))))
            except (TypeError, ValueError):
                raise HTTPException(400, "Cortes inválidos: quantidade de 1 a 30, duração de 15 a 180 s.")
            SESSAO.projeto["cortes"] = {"quantidade": n, "duracao": dur}
            salvo = timeline.ler_json(config.PROJETO_PADRAO, {}) or {}
            salvo["cortes"] = SESSAO.projeto["cortes"]
            timeline.salvar_json(config.PROJETO_PADRAO, salvo)
        if "jogo" in corpo and not corpo.get("demo"):          # vai no título e nas hashtags de cada corte
            jogo = str(corpo.get("jogo") or "").strip()[:40]
            if jogo:
                SESSAO.projeto["jogo"] = jogo
            else:
                SESSAO.projeto.pop("jogo", None)
        if not corpo.get("demo") and not SESSAO.entrada_existe():
            raise HTTPException(400, f"Não achei {SESSAO.projeto['entrada']}. Envie um vídeo ou rode a demonstração.")
        try:
            SESSAO.iniciar(corpo.get("etapas"), preparar_demo=bool(corpo.get("demo")))
        except RuntimeError as e:
            raise HTTPException(409, str(e))
        return {"ok": True}

    @app.post("/api/parar")
    def parar():
        SESSAO.parar()
        return {"ok": True}

    @app.post("/api/render")
    async def render(request: Request):
        corpo = await _json(request)
        tl = SESSAO.timeline_atual()
        if not tl:
            raise HTTPException(400, "Ainda não há edição para renderizar.")
        if corpo.get("qualidade") in ("rapida", "alta"):
            tl.setdefault("render", {})["qualidade"] = corpo["qualidade"]
            SESSAO.salvar()
        try:
            SESSAO.iniciar(["render"])
        except RuntimeError as e:
            raise HTTPException(409, str(e))
        return {"ok": True}

    def _editavel():
        if SESSAO.rodando():
            raise HTTPException(409, "Espere a edição terminar para mexer na linha do tempo.")
        tl = SESSAO.timeline_atual()
        if not tl:
            raise HTTPException(400, "Ainda não há linha do tempo.")
        return tl

    def _refazer_efeitos():
        """Força nova dos efeitos: replaneja na edição que está na tela (se ela não estiver rodando)."""
        tl = SESSAO.timeline_atual()
        if not tl or SESSAO.rodando():
            return
        novos = sonoplastia.replanejar(tl, SESSAO.pasta_atual() / "audio16k.wav")     # tira os antigos da faixa
        timeline.faixa(tl, "audio")["clipes"] += novos
        tl.setdefault("ondas", {})["efeitos"] = sonoplastia.onda(tl)
        SESSAO.salvar()
        BUS.publicar("estado", timeline=tl)

    @app.patch("/api/clipe")
    async def editar_clipe(request: Request):
        corpo = await _json(request)
        tl = _editavel()
        try:
            c = timeline.atualizar_clipe(tl, corpo["faixa"], corpo["id"], corpo.get("mudancas") or {})
        except KeyError:
            raise HTTPException(404, "Bloco não encontrado.")
        except (ValueError, TypeError) as e:
            raise HTTPException(400, str(e))
        SESSAO.salvar()
        BUS.publicar("clipe_mudou", _agente(request), faixa=corpo["faixa"], clipe=c)
        return {"clipe": c}

    @app.post("/api/clipe")
    async def novo_clipe(request: Request):
        corpo = await _json(request)
        tl = _editavel()
        faixa_id = corpo.get("faixa")
        c = dict(corpo.get("clipe") or {})
        try:
            f = timeline.faixa(tl, faixa_id)
            prefixo = {"cenas": "c", "legendas": "l", "destaques": "x", "audio": "m"}.get(faixa_id, "n")
            if faixa_id == "audio" and c.get("som") in sonoplastia.SONS:
                # efeito sonoro: basta dizer o som e o instante da batida
                c = {**sonoplastia.bloco(c["som"], float(c.get("instante", c.get("inicio"))), c.get("label", ""),
                                         tl["projeto"]["duracao"]), "ganho_db": float(c.get("ganho_db") or 0)}
                prefixo = "e"
            c["id"] = timeline.proximo_id(tl, prefixo)
            ini, fim = float(c["inicio"]), float(c["fim"])
        except (KeyError, ValueError, TypeError):
            raise HTTPException(400, "Bloco inválido: informe faixa, inicio e fim.")
        if not 0 <= ini < fim <= tl["projeto"]["duracao"] + 0.01:
            raise HTTPException(400, "Tempo fora do vídeo.")
        if faixa_id == "legendas" and not c.get("palavras"):
            c["palavras"] = timeline.redistribuir_palavras(c.get("texto", ""), ini, fim)
        f["clipes"].append(c)
        f["clipes"].sort(key=lambda x: x["inicio"])
        SESSAO.salvar()
        BUS.publicar("clipe", _agente(request), faixa=faixa_id, clipe=c, de=None)
        return {"clipe": c}

    @app.delete("/api/clipe")
    def apagar_clipe(request: Request, faixa: str, id: str):  # noqa: A002 - nome usado na API
        tl = _editavel()
        try:
            ok = timeline.remover_clipe(tl, faixa, id)
        except KeyError:
            ok = False
        if not ok:
            raise HTTPException(404, "Bloco não encontrado.")
        SESSAO.salvar()
        BUS.publicar("clipe_removido", _agente(request), faixa=faixa, id_clipe=id)
        return {"ok": True}

    @app.patch("/api/ajustes")
    async def ajustes(request: Request):
        corpo = await _json(request)
        tl = SESSAO.timeline_atual()
        if not tl:
            raise HTTPException(400, "Ainda não há linha do tempo.")
        nova_forca = (corpo.get("audio") or {}).get("efeitos_forca")
        if nova_forca is not None and nova_forca not in sonoplastia.FORCAS:
            raise HTTPException(400, "Força dos efeitos desconhecida.")
        for grupo in ("estilo", "audio"):
            for k, v in (corpo.get(grupo) or {}).items():
                if k in tl.get(grupo, {}) or k in ("trilha", "efeitos_forca"):
                    tl[grupo][k] = v
                    SESSAO.projeto.setdefault(grupo, {})[k] = v
        SESSAO.salvar()
        if nova_forca is not None:
            _refazer_efeitos()
        BUS.publicar("ajustes", _agente(request), estilo=tl["estilo"], audio=tl["audio"])
        return {"estilo": tl["estilo"], "audio": tl["audio"]}

    @app.get("/api/codigo/{etapa}")
    def codigo(etapa: str):
        e = agentes.POR_ID.get(etapa)
        if not e:
            raise HTTPException(404, "Etapa desconhecida.")
        arq = config.RAIZ / "backend" / "pipeline" / f"{e['modulo']}.py"
        return {"arquivo": f"backend/pipeline/{arq.name}", "codigo": arq.read_text(encoding="utf-8")}

    @app.patch("/api/projeto")
    async def configurar_projeto(request: Request):
        """Configurações > Edição: idioma, precisão da transcrição, volume final."""
        corpo = await _json(request)
        mudou = {}
        if "idioma" in corpo:
            if corpo["idioma"] not in ("pt", "en", "es", "auto"):
                raise HTTPException(400, "Idioma não suportado.")
            mudou["idioma"] = None if corpo["idioma"] == "auto" else corpo["idioma"]
        if "tendencias" in corpo:
            mudou["tendencias"] = bool(corpo["tendencias"])
        if "releitura" in corpo:
            mudou["releitura"] = bool(corpo["releitura"])
        if "whisper_modelo" in corpo:
            if corpo["whisper_modelo"] not in ("small", "medium", "large-v3"):
                raise HTTPException(400, "Modelo de transcrição desconhecido.")
            mudou["whisper_modelo"] = corpo["whisper_modelo"]
        audio = corpo.get("audio") or {}
        if "censura" in audio:
            mudou["audio"] = {**SESSAO.projeto.get("audio", {}), "censura": bool(audio["censura"])}
        if "efeitos_forca" in audio:
            if audio["efeitos_forca"] not in sonoplastia.FORCAS:
                raise HTTPException(400, "Força dos efeitos desconhecida.")
            mudou["audio"] = {**SESSAO.projeto.get("audio", {}), **mudou.get("audio", {}),
                              "efeitos_forca": audio["efeitos_forca"]}
            tl = SESSAO.timeline_atual()
            if tl and not SESSAO.rodando():
                tl.setdefault("audio", {})["efeitos_forca"] = audio["efeitos_forca"]
                _refazer_efeitos()
        if "alvo_lufs" in audio:
            try:
                lufs = float(audio["alvo_lufs"])
            except (TypeError, ValueError):
                raise HTTPException(400, "Volume final inválido.")
            if not -24 <= lufs <= -8:
                raise HTTPException(400, "Volume final fora da faixa (-24 a -8 LUFS).")
            mudou["audio"] = {**SESSAO.projeto.get("audio", {}), **mudou.get("audio", {}), "alvo_lufs": lufs}
            tl = SESSAO.timeline_atual()
            if tl and not SESSAO.rodando():
                tl.setdefault("audio", {})["alvo_lufs"] = lufs
                SESSAO.salvar()
        SESSAO.projeto.update(mudou)
        salvo = timeline.ler_json(config.PROJETO_PADRAO, {}) or {}
        for k, v in mudou.items():
            salvo[k] = {**salvo.get(k, {}), **v} if isinstance(v, dict) else v
        timeline.salvar_json(config.PROJETO_PADRAO, salvo)
        return {"projeto": {k: SESSAO.projeto.get(k) for k in ("idioma", "whisper_modelo", "releitura", "tendencias", "audio")}}

    @app.get("/api/tendencias")
    def ver_tendencias(jogo: str = ""):
        """A última pesquisa do G.R.I.O.T. (sem usar a internet) e os jogos conhecidos."""
        p = SESSAO.projeto or {}
        jogo = tendencias.limpar_jogo(jogo or p.get("jogo") or postagem.achar_jogo(p.get("nome"), p.get("entrada"))[0] or "GTA 6")
        guardada = tendencias.guardada(jogo)
        return {"jogo": jogo, "jogos": [n for n, _, _ in postagem.JOGOS], "canal": tendencias.canal_guardado(),
                "ideias": tendencias.ideias(guardada) if guardada else None}

    @app.post("/api/tendencias/pesquisar")
    async def pesquisar_tendencias(request: Request):
        """Pesquisa agora o que estão procurando do jogo. Só o nome do jogo sai do computador."""
        jogo = tendencias.limpar_jogo((await _json(request)).get("jogo"))
        if len(jogo) < 2 or tendencias.tem_palavrao(jogo):
            raise HTTPException(400, "Escreva o nome do jogo.")
        pesquisa = await run_in_threadpool(tendencias.pesquisar, jogo, True)
        return {"jogo": jogo, "ideias": tendencias.ideias(pesquisa)}

    @app.post("/api/tendencias/canal")
    async def ver_canal(request: Request):
        """Os últimos vídeos de um canal do YouTube (dados públicos), do que mais rendeu por dia para o que menos rendeu."""
        link = str((await _json(request)).get("link") or "").strip()
        try:
            dados = await run_in_threadpool(tendencias.canal, link)
        except ValueError as e:
            raise HTTPException(400, str(e))
        except OSError:
            raise HTTPException(502, "O YouTube não respondeu agora. Confira a internet e tente de novo.")
        tendencias.canal_guardado(link)
        return dados

    @app.get("/api/biblioteca")
    def ver_biblioteca():
        """Aba Biblioteca: os vídeos prontos de output/ com título e legenda do post."""
        return {"videos": biblioteca.listar()}

    @app.post("/api/biblioteca/situacao")
    async def situacao_na_biblioteca(request: Request):
        """Aprovar / marcar como publicado / voltar para revisar um vídeo da Biblioteca."""
        corpo = await _json(request)
        try:
            situacao = biblioteca.marcar(corpo.get("chave"), corpo.get("situacao"))
            nuvem.acordar()                                  # a lista no GitHub mostra a mesma situação
            return {"situacao": situacao}
        except ValueError as e:
            raise HTTPException(400, str(e))
        except FileNotFoundError as e:
            raise HTTPException(404, str(e))

    @app.get("/api/nuvem")
    def ver_nuvem():
        """Biblioteca no GitHub: ligada ou não, quantos vídeos já foram e o link de cada um (a chave nunca sai daqui)."""
        return nuvem.estado()

    @app.post("/api/nuvem/{acao}")
    async def mudar_nuvem(acao: str, request: Request):
        """ligar (com a chave), desligar, pausar, continuar ou salvar (tenta de novo agora)."""
        corpo = await _json(request)
        acoes = {"ligar": lambda: nuvem.ligar(corpo.get("chave"), corpo.get("publico") is True), "desligar": nuvem.desligar, "pausar": lambda: nuvem.pausar(True),
                 "continuar": lambda: nuvem.pausar(False), "salvar": lambda: (nuvem.acordar(), nuvem.estado())[1]}
        if acao not in acoes:
            raise HTTPException(404, "Ação desconhecida.")
        try:
            return await run_in_threadpool(acoes[acao])
        except ValueError as e:
            raise HTTPException(400, str(e))
        except nuvem.ErroGitHub as e:
            raise HTTPException(502, str(e))
        except OSError:
            raise HTTPException(503, "Não consegui falar com o GitHub agora. Confira a internet e tente de novo.")

    @app.post("/api/abrir-pasta")
    async def abrir_pasta(request: Request):
        """Abre output/, input/… no explorador de arquivos do PC (o sistema roda no PC do dono)."""
        corpo = await _json(request)
        pastas = {"output": config.OUTPUT, "input": config.INPUT, "broll": config.INPUT / "broll",
                  "music": config.INPUT / "music"}
        alvo = pastas.get(corpo.get("pasta"))
        if alvo is None:
            raise HTTPException(400, "Pasta desconhecida.")
        if corpo.get("pasta") == "output" and corpo.get("sub"):      # a pasta de um corte (Biblioteca)
            alvo = biblioteca.pasta_segura(corpo["sub"])
            if alvo is None:
                raise HTTPException(404, "Essa pasta não existe mais em output/.")
        alvo.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform.startswith("win"):
                os.startfile(alvo)  # noqa: S606 - pasta fixa, da lista acima
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(alvo)])
        except (OSError, AttributeError):
            raise HTTPException(501, f"Não consegui abrir a pasta. Ela fica em {alvo}.")
        return {"ok": True, "pasta": str(alvo)}

    @app.post("/api/desligar")
    def desligar():
        """Botão "Fechar o programa": para a edição em andamento e encerra o servidor."""
        SESSAO.parar()
        import threading
        threading.Timer(0.8, lambda: os._exit(0)).start()
        return {"ok": True}

    @app.get("/api/grafo")
    def ver_grafo():
        return grafo.grafo()

    @app.post("/api/grafo/atualizar")
    async def atualizar_grafo():
        ok, msg = await asyncio.to_thread(grafo.atualizar)
        if not ok:
            raise HTTPException(503, msg)
        return {"ok": True, "mensagem": msg, **grafo.grafo()}

    @app.put("/api/enviar")
    async def enviar(request: Request, tipo: str = "video", nome: str = "video.mp4"):
        destino_dir = {"video": config.INPUT, "broll": config.INPUT / "broll", "musica": config.INPUT / "music"}.get(tipo)
        ext = Path(nome).suffix.lower()
        permitidas = {"video": config.VIDEO_EXT, "broll": config.VIDEO_EXT | config.IMAGEM_EXT, "musica": config.AUDIO_EXT}
        if destino_dir is None or ext not in permitidas[tipo]:
            raise HTTPException(400, "Tipo de arquivo não aceito.")
        if SESSAO.rodando():
            raise HTTPException(409, "Espere a edição atual terminar.")
        destino_dir.mkdir(parents=True, exist_ok=True)
        limpo = timeline.slug(Path(nome).stem) + ext
        destino = destino_dir / (f"video{ext}" if tipo == "video" else limpo)
        tmp = destino.with_suffix(destino.suffix + ".parcial")
        try:
            tamanho = int(request.headers.get("content-length") or 0)
        except ValueError:
            tamanho = 0
        if tamanho + 500e6 > shutil.disk_usage(destino_dir).free:
            raise HTTPException(507, f"Falta espaço no disco: o arquivo tem {tamanho / 1e9:.1f} GB. Libere espaço e envie de novo.")
        try:
            with open(tmp, "wb") as f:
                async for bloco in request.stream():
                    f.write(bloco)
            try:
                os.replace(tmp, destino)                     # na hora, mesmo com um vídeo de 10 GB
            except OSError:                                  # o Windows não troca um arquivo que está aberto: copia por cima
                await run_in_threadpool(shutil.move, tmp, destino)
        except OSError:
            raise HTTPException(507, "Não consegui gravar o vídeo. Confira o espaço no disco, feche o vídeo se ele estiver aberto em outro programa e envie de novo.")
        finally:
            tmp.unlink(missing_ok=True)                      # envio interrompido não deixa gigabytes para trás
        if tipo == "video":
            p = timeline.carregar_projeto()
            p["entrada"] = destino.relative_to(config.RAIZ).as_posix()
            p["nome"] = Path(nome).stem.replace("-", " ").replace("_", " ")[:60] or "Meu vídeo"
            salvo = timeline.ler_json(config.PROJETO_PADRAO, {}) or {}
            salvo.update({"nome": p["nome"], "entrada": p["entrada"]})
            timeline.salvar_json(config.PROJETO_PADRAO, salvo)
            SESSAO.abrir(timeline.carregar_projeto())
        return {"ok": True, "arquivo": destino.relative_to(config.RAIZ).as_posix()}

    @app.get("/media/{caminho:path}")
    def midia(caminho: str):
        alvo = (config.RAIZ / caminho).resolve()
        raiz = config.RAIZ.resolve()
        if not any(alvo.is_relative_to(raiz / p) for p in PASTAS_MIDIA) or not alvo.is_file():
            raise HTTPException(404, "Arquivo não encontrado.")
        return FileResponse(alvo, headers={"Cache-Control": "no-cache"})

    return app


def _agente(request):
    a = (request.headers.get("x-agente") or "voce").lower()
    return a if a in agentes.AGENTES or a in ("voce", "claude") else "voce"


async def _json(request):
    try:
        corpo = await request.json()
        return corpo if isinstance(corpo, dict) else {}
    except (ValueError, json.JSONDecodeError):
        return {}

