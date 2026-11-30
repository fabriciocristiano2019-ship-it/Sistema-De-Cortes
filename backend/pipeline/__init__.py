"""Roda as sete etapas em ordem, cada uma pelo seu agente, publicando cada movimento.

Uma etapa é um módulo com ``executar(ctx)``. Ela lê e muda o ``ctx.tl`` (o
documento da linha do tempo) e chama ``ctx.ev(...)`` para tudo o que o sistema
deve mostrar acontecendo: a página anima esses eventos um por um.
"""
import importlib
import time
import traceback
from urllib.parse import quote
from pathlib import Path

from .. import config, timeline
from ..agentes import AGENTES, ETAPAS, POR_ID


class Cancelado(Exception):
    pass


class Contexto:
    def __init__(self, projeto, pasta, bus, demo=False):
        self.projeto = projeto
        self.pasta = Path(pasta)
        self.bus = bus
        self.demo = demo
        self.tl = None
        self.extra = {}
        self._cancelar = False
        self.pasta.mkdir(parents=True, exist_ok=True)

    # -- eventos -----------------------------------------------------------
    def ev(self, tipo, agente=None, **dados):
        return self.bus.publicar(tipo, agente, **dados)

    def log(self, texto, nivel="info", agente=None):
        return self.ev("log", agente, nivel=nivel, texto=str(texto))

    def tarefa(self, agente, texto, estado="trabalhando"):
        return self.ev("agente", agente, tarefa=texto, estado=estado)

    def cartao(self, agente, cartao, titulo, estado="abrir"):
        return self.ev("cartao", agente, cartao=cartao, titulo=titulo, estado=estado)

    def item(self, agente, cartao, **item):
        return self.ev("item", agente, cartao=cartao, item=item)

    def clipe(self, agente, faixa_id, clipe, de=None):
        timeline.faixa(self.tl, faixa_id)["clipes"].append(clipe)
        return self.ev("clipe", agente, faixa=faixa_id, clipe=clipe, de=de)

    def estado(self):
        """Retrato completo, para uma página aberta no meio da edição começar do lugar certo."""
        self.salvar()
        return self.ev("estado", timeline=self.tl)

    # -- arquivos ----------------------------------------------------------
    def caminho(self, *partes):
        p = self.pasta.joinpath(*partes)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    @staticmethod
    def url(caminho):
        """Endereço que o sistema usa para carregar um arquivo da pasta do projeto."""
        rel = Path(caminho).resolve().relative_to(config.RAIZ)
        return "/media/" + quote(rel.as_posix())          # pastas dos cortes têm espaço e acento

    def salvar(self):
        if self.tl is not None:
            timeline.salvar_json(self.pasta / "timeline.json", self.tl)

    # -- controle ----------------------------------------------------------
    def cancelar(self):
        self._cancelar = True

    def cancelado(self):
        return self._cancelar

    def checar(self):
        if self._cancelar:
            raise Cancelado()


def executar(ctx, etapas=None):
    """Roda ``etapas`` (ids; padrão: todas) na ordem do pipeline. Devolve True se der certo."""
    escolhidas = [e for e in ETAPAS if not etapas or e["id"] in etapas]
    ctx.ev("execucao", "jarvis", estado="inicio", etapas=[e["id"] for e in escolhidas],
           demo=ctx.demo, projeto=ctx.projeto["nome"])
    ctx.tarefa("jarvis", "Distribuindo o trabalho entre os agentes")
    for e in ETAPAS:
        if e in escolhidas:
            ctx.ev("etapa", e["agente"], etapa=e["id"], estado="aguardando")
    inicio_total = time.time()
    for e in escolhidas:
        agente = e["agente"]
        ctx.ev("etapa", agente, etapa=e["id"], estado="processando")
        ctx.ev("codigo", agente, etapa=e["id"], modulo=e["modulo"])
        ctx.tarefa(agente, e["titulo"])
        t0 = time.time()
        try:
            ctx.checar()
            mod = importlib.import_module(f".{e['modulo']}", __package__)
            detalhe = mod.executar(ctx) or ""
            ctx.checar()
        except Cancelado:
            ctx.ev("etapa", agente, etapa=e["id"], estado="parado")
            ctx.ev("execucao", "jarvis", estado="parado")
            ctx.tarefa(agente, "Parado", estado="livre")
            return False
        except Exception as err:  # noqa: BLE001 - aparece no sistema, nunca é engolido
            ctx.log(f"{AGENTES[agente]['nome']}: {err}", "erro", agente)
            ctx.log(traceback.format_exc(limit=6), "detalhe", agente)
            ctx.ev("etapa", agente, etapa=e["id"], estado="erro", detalhe=str(err))
            ctx.ev("execucao", "jarvis", estado="erro", erro=f"{e['titulo']}: {err}")
            ctx.tarefa(agente, "Encontrou um problema", estado="livre")
            ctx.salvar()
            return False
        dt = time.time() - t0
        ctx.ev("etapa", agente, etapa=e["id"], estado="concluido", detalhe=detalhe, segundos=round(dt, 1))
        ctx.tarefa(agente, "Concluído", estado="livre")
        ctx.estado()
    ctx.ev("execucao", "jarvis", estado="fim", segundos=round(time.time() - inicio_total, 1))
    ctx.tarefa("jarvis", "Vídeo pronto", estado="livre")
    return True


def titulo_etapa(etapa_id):
    return POR_ID[etapa_id]["titulo"]
