"""Um GitHub pequeno, que roda só neste computador, com as rotas que o envio da Biblioteca usa. Também imita as falhas."""
import base64
import hashlib
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

CHAVE = "github_pat_" + "Aa1" * 20


class GitHub:
    def __init__(self):
        self.privado, self.existe, self.so_leitura, self.chave = True, True, False, CHAVE
        # o main é o programa; os arquivos da Biblioteca ficam no ramo dela
        self.main, self.tem_ramo, self.arvores = {"README.md": b"o programa", "backend/x.py": b"codigo"}, False, {}
        self.arquivos, self.lancamentos, self.ativos, self.conteudo = {}, {}, {}, {}
        self.pedidos, self.falhas, self.commits, self._n = [], [], 0, 0
        dono = self

        class Rota(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _responder(self, codigo, corpo=None, cab=()):
                dados = b"" if corpo is None else json.dumps(corpo).encode()
                self.send_response(codigo)
                for k, v in cab:
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)

            def _tudo(self):
                dono.atender(self)

            do_GET = do_POST = do_PUT = do_DELETE = _tudo

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Rota)
        self.servidor.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.servidor.server_port}"
        threading.Thread(target=self.servidor.serve_forever, args=(0.01,), daemon=True).start()

    def fechar(self):
        self.servidor.shutdown()
        self.servidor.server_close()

    def novo_id(self):
        self._n += 1
        return self._n

    def falhar(self, padrao, *como):
        """A próxima vez que "MÉTODO /caminho" casar com o padrão, falha assim: código, "cair", "sumir" ou "estragar"."""
        self.falhas += [(padrao, c) for c in como]

    def nomes(self):
        return sorted(a["name"] for a in self.ativos.values() if a["state"] == "uploaded")

    def texto(self, nome):
        return self.arquivos[nome].decode()

    def atender(self, h):
        partes = urlsplit(h.path)
        caminho, busca = partes.path, {k: v[0] for k, v in parse_qs(partes.query).items()}
        rota = f"{h.command} {caminho}"
        self.pedidos.append((rota, dict(h.headers)))
        falha = next((f for f in self.falhas if re.search(f[0], rota)), None)
        if falha:
            self.falhas.remove(falha)
        como = falha[1] if falha else None
        tamanho = int(h.headers.get("Content-Length") or 0)
        if como == "cair":                                   # a internet cai com o envio pela metade
            pedaco = h.rfile.read(tamanho // 2)
            if "/assets" in caminho:
                self._ativo(caminho, busca, pedaco, "starter")
            h.close_connection = True
            h.connection.close()
            return None
        corpo = h.rfile.read(tamanho) if tamanho else b""
        if len(corpo) < tamanho:                             # quem enviava parou no meio (pausa ou programa fechado)
            if "/assets" in caminho:
                self._ativo(caminho, busca, corpo, "starter")
            h.close_connection = True
            return None
        if isinstance(como, int):
            return h._responder(como, {"message": "falha de teste"}, [("retry-after", "7")] if como == 429 else
                                [("Location", "http://127.0.0.1:9/roubo")] if como in (301, 302) else [])
        if h.headers.get("Authorization") != f"Bearer {self.chave}":
            return h._responder(401, {"message": "Bad credentials"})
        if caminho == "/user":
            return h._responder(200, {"login": "dono"})
        if not caminho.startswith("/repos/dono/Sistema-De-Cortes") or not self.existe:
            return h._responder(404, {"message": "Not Found"})
        resto = unquote(caminho[len("/repos/dono/Sistema-De-Cortes"):])
        if not resto:
            return h._responder(200, {"private": self.privado, "full_name": "dono/Sistema-De-Cortes", "archived": False, "permissions": {"push": True}})
        if h.command != "GET" and self.so_leitura:
            return h._responder(403, {"message": "Resource not accessible by personal access token"})
        if resto == "/git/ref/heads/biblioteca":
            return h._responder(200, {"object": {"sha": "f" * 40}}) if self.tem_ramo else h._responder(404, {"message": "Not Found"})
        if resto in ("/git/trees", "/git/commits"):
            pedido, chave = json.loads(corpo), str(self.novo_id())
            if resto == "/git/trees":
                assert "base_tree" not in pedido             # nada do programa vai junto
                self.arvores[chave] = {f["path"]: f["content"].encode() for f in pedido["tree"]}
            else:
                assert pedido["parents"] == []
                self.arvores[chave] = self.arvores[pedido["tree"]]
            return h._responder(201, {"sha": chave})
        if resto == "/git/refs":
            pedido = json.loads(corpo)
            assert pedido["ref"] == "refs/heads/biblioteca" and not self.tem_ramo
            self.tem_ramo, self.arquivos = True, dict(self.arvores[pedido["sha"]])
            return h._responder(201, {})
        if resto.startswith("/contents/"):
            nome = resto[len("/contents/"):]
            ramo = json.loads(corpo).get("branch") if h.command == "PUT" else busca.get("ref")
            if ramo != "biblioteca":                         # sem dizer o ramo, o GitHub grava no main: aqui isso é erro
                if h.command == "PUT":
                    self.main[nome] = b"ESTRAGADO"
                return h._responder(500, {"message": "ramo errado"})
            if not self.tem_ramo:
                return h._responder(404, {"message": "Not Found"})
            if h.command == "PUT":
                pedido = json.loads(corpo)
                atual = self.arquivos.get(nome)
                if atual is not None and pedido.get("sha") != self.sha(atual):
                    return h._responder(409 if pedido.get("sha") else 422, {"message": "sha"})
                self.arquivos[nome] = base64.b64decode(pedido["content"])
                self.commits += 1
                return h._responder(200 if atual is not None else 201, {"content": {}})
            if nome not in self.arquivos:
                return h._responder(404, {"message": "Not Found"})
            dados = self.arquivos[nome]
            grande = len(dados) > 1_000_000
            return h._responder(200, {"sha": self.sha(dados), "encoding": "none" if grande else "base64",
                                      "content": "" if grande else base64.encodebytes(dados).decode()})
        if resto.startswith("/git/blobs/"):
            dados = next(d for d in self.arquivos.values() if self.sha(d) == resto.rsplit("/", 1)[1])
            return h._responder(200, {"content": base64.encodebytes(dados).decode()})
        if resto.startswith("/releases/tags/"):
            lanc = self.lancamentos.get(resto.rsplit("/", 1)[1])
            return h._responder(200, lanc) if lanc else h._responder(404, {"message": "Not Found"})
        if resto == "/releases" and h.command == "POST":
            pedido = json.loads(corpo)
            if not self.tem_ramo or pedido.get("target_commitish") != "biblioteca" or pedido.get("make_latest") != "false":
                return h._responder(422, {"message": "Validation Failed"})
            lanc = {"id": self.novo_id(), "tag_name": pedido["tag_name"], "name": pedido["name"]}
            self.lancamentos[lanc["tag_name"]] = lanc
            return h._responder(201, lanc)
        m = re.fullmatch(r"/releases/assets/(\d+)", resto)
        if m and h.command == "DELETE":
            self.ativos.pop(int(m[1]))
            return h._responder(204)
        m = re.fullmatch(r"/releases/(\d+)/assets", resto)
        if m and h.command == "GET":
            lista = [a for a in self.ativos.values() if a["lanc"] == int(m[1])]
            de = (int(busca["page"]) - 1) * int(busca["per_page"])
            return h._responder(200, lista[de:de + int(busca["per_page"])])
        if m and h.command == "POST":
            if any(a["name"] == busca["name"] and a["lanc"] == int(m[1]) for a in self.ativos.values()):
                return h._responder(422, {"message": "Validation Failed", "errors": [{"code": "already_exists"}]})
            ativo = self._ativo(caminho, busca, corpo[:-1] + b"?" if como == "estragar" else corpo, "uploaded")
            if como == "sumir":                              # chegou inteiro, mas a resposta se perdeu
                h.close_connection = True
                h.connection.close()
                return None
            return h._responder(201, ativo)
        return h._responder(404, {"message": "Not Found"})

    def _ativo(self, caminho, busca, dados, situacao):
        lanc = int(re.search(r"/releases/(\d+)/assets", caminho)[1])
        ativo = {"id": self.novo_id(), "lanc": lanc, "name": busca["name"], "label": busca.get("label"), "state": situacao, "size": len(dados),
                 "digest": f"sha256:{hashlib.sha256(dados).hexdigest()}" if situacao == "uploaded" else None}
        self.ativos[ativo["id"]] = ativo
        self.conteudo[ativo["name"]] = dados
        return ativo

    @staticmethod
    def sha(dados):
        return hashlib.sha1(b"blob %d\0" % len(dados) + dados).hexdigest()
