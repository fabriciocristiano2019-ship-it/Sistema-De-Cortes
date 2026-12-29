"""O projeto atual do sistema: qual vídeo, onde ficam os arquivos e a thread do
pipeline. Um projeto de cada vez, como uma mesa com um vídeo em cima."""
import copy
import threading
from pathlib import Path

from . import config, cortes, demo, entrega, pipeline, tendencias, timeline
from .events import BUS


class Sessao:
    def __init__(self):
        self.projeto = None
        self.pasta = None
        self.tl = None
        self.ctx = None
        self.thread = None
        self.estado = "parado"         # parado | preparando | rodando | pronto | erro
        self.erro = None
        self.sub = None                # o corte em edição / o último corte editado (modo cortes)
        self.cortes = []               # plano + resultados da última rodada do modo cortes
        self.lock = threading.RLock()

    # -- projeto -----------------------------------------------------------
    def abrir(self, projeto):
        with self.lock:
            self.projeto = projeto
            self.pasta = config.DATA / timeline.slug(projeto["nome"])
            self.pasta.mkdir(parents=True, exist_ok=True)
            timeline.salvar_json(self.pasta / "project.json", projeto)
            BUS.abrir_arquivo(self.pasta / "events.jsonl")
            self.tl = timeline.ler_json(self.pasta / "timeline.json")
            if self.tl and self.tl.get("render", {}).get("estado") == "pronto":
                self.estado = "pronto"
            return self

    def abrir_padrao(self, demo_mode=False):
        if demo_mode:
            base = timeline.carregar_projeto(None if not config.PROJETO_PADRAO.exists() else config.PROJETO_PADRAO)
            return self.abrir(timeline._mesclar(base, self._demo_projeto()))
        return self.abrir(timeline.carregar_projeto())

    @staticmethod
    def _demo_projeto():
        return copy.deepcopy(demo.PROJETO)

    def entrada_existe(self):
        if not self.projeto:
            return False
        p = Path(self.projeto["entrada"])
        return (p if p.is_absolute() else config.RAIZ / p).exists()

    # -- execução ----------------------------------------------------------
    def rodando(self):
        return self.thread is not None and self.thread.is_alive()

    def iniciar(self, etapas=None, preparar_demo=False):
        with self.lock:
            if self.rodando():
                raise RuntimeError("Já tem uma edição rodando.")
            completo = not etapas or etapas[0] == "audio"
            if completo:
                BUS.abrir_arquivo(self.pasta / "events.jsonl", limpar=True)
                self.sub = None
                tendencias.comecar(self.projeto, BUS)           # o G.R.I.O.T. pesquisa por trás; ninguém espera por ele
            n_cortes = int((self.projeto.get("cortes") or {}).get("quantidade") or 1)
            em_cortes = completo and n_cortes > 1 and not self.projeto.get("demo")
            projeto = self.sub or self.projeto
            pasta = config.DATA / timeline.slug(projeto["nome"]) if self.sub else self.pasta
            ctx = pipeline.Contexto(copy.deepcopy(projeto), pasta, BUS, demo=bool(projeto.get("demo")))
            if not completo:
                ctx.tl = copy.deepcopy(self.tl) or timeline.ler_json(pasta / "timeline.json")
                if not ctx.tl:
                    raise RuntimeError("Ainda não existe edição para renderizar. Rode o pipeline completo primeiro.")
            self.ctx = ctx
            self._mestre = ctx
            self.estado = "preparando" if preparar_demo else "rodando"
            self.erro = None

            def trabalho():
                try:
                    if preparar_demo:
                        BUS.publicar("log", "jarvis", nivel="info", texto="Preparando a mídia da demonstração…")
                        demo.preparar(avisar=lambda t: BUS.publicar("log", "jarvis", nivel="info", texto=t))
                        self.estado = "rodando"
                    ok = self._cortes(ctx) if em_cortes else pipeline.executar(ctx, etapas)
                    atual = self.ctx or ctx
                    self.estado = "pronto" if ok else ("parado" if atual.cancelado() else "erro")
                except Exception as e:  # noqa: BLE001 - informado no sistema
                    self.estado, self.erro = "erro", str(e)
                    BUS.publicar("execucao", "jarvis", estado="erro", erro=str(e))
                finally:
                    atual = self.ctx or ctx
                    if atual.tl is not None:
                        self.tl = atual.tl

            self.thread = threading.Thread(target=trabalho, daemon=True)
            self.thread.start()

    def _cortes(self, ctx):
        """Modo cortes: a A.I.D.A. escolhe os momentos e cada corte roda o pipeline inteiro."""
        c = self.projeto.get("cortes") or {}
        ctx.ev("cortes_inicio", "aida", quantidade=int(c.get("quantidade", 3)), duracao=float(c.get("duracao", 45)))
        planos = cortes.preparar(ctx, int(c.get("quantidade", 3)), float(c.get("duracao", 45)))
        self.cortes = [{k: pl[k] for k in ("n", "ini", "fim", "titulo", "nota", "thumb")} for pl in planos]
        pasta_saida = entrega.pasta_da_rodada(self.projeto)
        for item, plano in zip(self.cortes, planos):
            if ctx.cancelado():
                return False
            sub = cortes.sub_projeto(self.projeto, plano, pasta_saida)
            ctx_k = pipeline.Contexto(sub, config.DATA / timeline.slug(sub["nome"]), BUS)
            self.ctx, self.sub = ctx_k, sub
            ctx.ev("corte_inicio", "aida", n=plano["n"], total=len(planos), titulo=plano["titulo"])
            if ctx.cancelado():
                return False
            if not pipeline.executar(ctx_k):
                if ctx.cancelado() or ctx_k.cancelado():
                    return False
                # um corte com erro não trava os outros: avisa e segue para o próximo
                item["erro"] = True
                ctx.log(f"O corte {plano['n']} deu erro e ficou para trás; seguindo para o próximo.", "erro", "aida")
                ctx.ev("corte_pronto", "aida", n=plano["n"], total=len(planos), url=None, titulo=plano["titulo"],
                       erro=True)
                continue
            item["url"] = (ctx_k.tl.get("render") or {}).get("url")
            item["postagem"] = (ctx_k.tl.get("render") or {}).get("postagem")
            ctx.ev("corte_pronto", "aida", n=plano["n"], total=len(planos), url=item["url"], titulo=plano["titulo"],
                   postagem=item["postagem"])
            self.tl = ctx_k.tl
        ctx.ev("cortes_prontos", "aida", cortes=self.cortes)
        return any(not c.get("erro") for c in self.cortes)

    def parar(self):
        for c in {id(x): x for x in (self.ctx, getattr(self, "_mestre", None)) if x}.values():
            c.cancelar()

    # -- edições vindas da página (ou do Claude Code pela API) ----------------
    def timeline_atual(self):
        if self.ctx is not None and self.ctx.tl is not None:
            return self.ctx.tl
        return self.tl

    def pasta_atual(self):
        """Onde ficam os arquivos da edição que está na tela (o último corte, no modo cortes)."""
        return config.DATA / timeline.slug(self.sub["nome"]) if self.sub else self.pasta

    def salvar(self):
        tl = self.timeline_atual()
        if tl is not None:
            timeline.salvar_json(self.pasta_atual() / "timeline.json", tl)
            self.tl = tl


SESSAO = Sessao()
