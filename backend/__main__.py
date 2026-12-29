"""python -m backend [--demo] [--so-terminal] [--porta 3010] [--entrada input/video.mp4] [--cortes 3 --duracao 45]

Liga o sistema em http://localhost:3010 e, quando há um vídeo (ou com
--demo), edita ele ao vivo na sua frente. --so-terminal roda as mesmas
etapas só no terminal e grava o vídeo em output/.
"""
import argparse
import sys
import threading
import time
import webbrowser

from . import config


def _imprimir(ev):
    tipo = ev["tipo"]
    if tipo == "log":
        if ev.get("nivel") != "detalhe":
            print(f"  {ev.get('texto')}", flush=True)
    elif tipo == "etapa" and ev.get("estado") in ("processando", "concluido", "erro"):
        marca = {"processando": "▶", "concluido": "✓", "erro": "✗"}[ev["estado"]]
        print(f"{marca} {ev['etapa']} {ev.get('detalhe', '')}", flush=True)
    elif tipo == "render" and ev.get("quadros"):
        print(f"\r  {ev.get('fase')}: quadro {ev['quadro']} / {ev['quadros']}   ", end="", flush=True)
    elif tipo == "cortes_plano":
        for c in ev["cortes"]:
            print(f"  ✂ corte {c['n']}: {c['ini']:.1f}–{c['fim']:.1f} s · {c['titulo']} (nota {c['nota']})", flush=True)
    elif tipo == "corte_inicio":
        print(f"\n=== Corte {ev['n']} de {ev['total']}: {ev['titulo']} ===", flush=True)
    elif tipo == "render_fim":
        print(f"\n  ⇒ {ev.get('saida')}", flush=True)
        if ev.get("postagem"):
            print(f"  Título para postar: {ev['postagem']['titulo']}", flush=True)


def main(argv=None):
    for saida in (sys.stdout, sys.stderr):          # no Windows, "▶" e "✓" derrubavam o programa quando a saída não era uma janela
        if hasattr(saida, "reconfigure"):
            saida.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(prog="python -m backend", description="Sistema de Cortes: edição de vídeo vertical ao vivo.")
    ap.add_argument("--demo", action="store_true", help="gera mídia de demonstração e edita ela (sem chaves de API)")
    ap.add_argument("--so-terminal", "--headless", dest="headless", action="store_true",
                    help="só as etapas, no terminal, sem abrir a tela do sistema")
    ap.add_argument("--entrada", help="vídeo a editar (padrão: o de project.json, input/video.mp4)")
    ap.add_argument("--etapas", help="ex.: render  ou  legendas,montagem,render")
    ap.add_argument("--porta", type=int, default=config.PORTA)
    ap.add_argument("--sem-navegador", action="store_true", help="não abrir o navegador sozinho")
    ap.add_argument("--nao-iniciar", action="store_true", help="abre o sistema sem começar a editar")
    ap.add_argument("--cortes", type=int, help="vídeo longo: quantos vídeos curtos fazer (ex.: 3)")
    ap.add_argument("--duracao", type=float, help="duração de cada corte em segundos (padrão 45)")
    a = ap.parse_args(argv)

    config.carregar_env()
    config.garantir_pastas()
    from .events import BUS
    from .sessao import SESSAO

    SESSAO.abrir_padrao(demo_mode=a.demo)
    if a.entrada:
        SESSAO.projeto["entrada"] = a.entrada
        SESSAO.abrir(SESSAO.projeto)
    if a.cortes:
        SESSAO.projeto["cortes"] = {"quantidade": max(1, min(30, a.cortes)),
                                    "duracao": a.duracao or SESSAO.projeto.get("cortes", {}).get("duracao", 45)}
    etapas = [e.strip() for e in a.etapas.split(",")] if a.etapas else None
    precisa_demo = a.demo

    if a.headless:
        visto = [BUS.ultimo_id]

        def seguir():
            while True:
                for ev in BUS.esperar(visto[0], 1.0):
                    visto[0] = ev["id"]
                    _imprimir(ev)

        threading.Thread(target=seguir, daemon=True).start()
        if not precisa_demo and not SESSAO.entrada_existe() and not etapas:
            print(f"Não achei {SESSAO.projeto['entrada']}. Coloque o vídeo lá ou rode com --demo.")
            return 1
        SESSAO.iniciar(etapas, preparar_demo=precisa_demo)
        SESSAO.thread.join()
        time.sleep(1.2)
        print(f"\nEstado final: {SESSAO.estado}" + (f"\n{SESSAO.erro}" if SESSAO.erro else ""))
        return 0 if SESSAO.estado == "pronto" else 1

    import uvicorn
    from . import nuvem
    from .server import criar_app
    nuvem.acordar()                     # vídeos que ficaram faltando salvar no GitHub
    app = criar_app()
    url = f"http://localhost:{a.porta}"
    pode_rodar = precisa_demo or SESSAO.entrada_existe()
    if not a.nao_iniciar and pode_rodar and SESSAO.estado != "pronto" or (precisa_demo and not a.nao_iniciar):
        app.state.iniciar_quando_abrir = {"etapas": etapas, "demo": precisa_demo}
    print(f"\n  Sistema de Cortes no ar: {url}\n  (Ctrl+C para fechar)\n", flush=True)
    if not a.sem_navegador:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=a.porta, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
