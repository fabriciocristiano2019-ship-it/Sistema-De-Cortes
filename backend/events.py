"""O fluxo da edição ao vivo.

Tudo o que os agentes fazem e aparece na tela é um evento: "F.R.I.D.A.Y. ouviu
estas palavras", "E.D.I.T.H. soltou esta cena de apoio na linha do tempo aos 12,4 s".
O pipeline publica os eventos na sua thread; a página recebe por Server-Sent
Events e anima cada um (o cursor voa, pega e solta).

Os eventos também vão para o ``events.jsonl``, para uma edição pronta poder
ser revista do começo, exatamente como aconteceu.
"""
import json
import threading
import time
from pathlib import Path


class Barramento:
    def __init__(self):
        self._eventos = []
        self._cond = threading.Condition()
        self._arquivo = None
        self._proximo = 1

    def abrir_arquivo(self, caminho, limpar=False):
        """Grava os eventos em ``caminho`` (um JSON por linha)."""
        caminho = Path(caminho)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        with self._cond:
            if limpar:
                caminho.write_text("", encoding="utf-8")
                self._eventos = []
            elif caminho.exists() and not self._eventos:
                for linha in caminho.read_text(encoding="utf-8", errors="replace").splitlines():
                    try:
                        ev = json.loads(linha)
                    except ValueError:
                        continue
                    if isinstance(ev, dict) and isinstance(ev.get("id"), int):
                        self._eventos.append(ev)
                if self._eventos:
                    self._proximo = max(e.get("id", 0) for e in self._eventos) + 1
            self._arquivo = caminho

    def publicar(self, tipo, agente=None, **dados):
        with self._cond:
            ev = {**dados, "id": self._proximo, "t": round(time.time(), 3), "tipo": tipo}   # os dados do evento nunca sobrescrevem estes
            if agente:
                ev["agente"] = agente
            self._proximo += 1
            linha = json.dumps(ev, ensure_ascii=False)
            ev = json.loads(linha)          # congelado agora: mudanças depois na linha do tempo não vazam para ele
            self._eventos.append(ev)
            if self._arquivo:
                with open(self._arquivo, "a", encoding="utf-8") as f:
                    f.write(linha + "\n")
            self._cond.notify_all()
            return ev

    def depois_de(self, ultimo_id):
        with self._cond:
            if not self._eventos or self._eventos[-1]["id"] <= ultimo_id:
                return []
            # os ids só crescem: anda de trás para frente
            i = len(self._eventos)
            while i > 0 and self._eventos[i - 1]["id"] > ultimo_id:
                i -= 1
            return self._eventos[i:]

    def esperar(self, ultimo_id, timeout=15.0):
        """Espera até existir um evento depois de ``ultimo_id`` (ou até o tempo acabar)."""
        with self._cond:
            if not (self._eventos and self._eventos[-1]["id"] > ultimo_id):
                self._cond.wait(timeout)
        return self.depois_de(ultimo_id)

    def todos(self):
        with self._cond:
            return list(self._eventos)

    @property
    def ultimo_id(self):
        with self._cond:
            return self._eventos[-1]["id"] if self._eventos else 0

    def reiniciar(self):
        with self._cond:
            self._eventos = []
            if self._arquivo:
                self._arquivo.write_text("", encoding="utf-8")
            self._cond.notify_all()


BUS = Barramento()
