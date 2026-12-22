"""Testes das quebras de legenda: fácil de ler, sem palavra solta, tempo suficiente na tela."""
import random

from backend import texto
from backend.pipeline import s5_legendas


def _fala(frase, ini=0.0, dura=0.28, passo=0.32):
    return [{"p": p, "i": round(ini + k * passo, 3), "f": round(ini + k * passo + dura, 3)} for k, p in enumerate(frase.split())]


def _textos(frase, por_bloco=3, **k):
    return [b["texto"] for b in s5_legendas.blocos(_fala(frase, **k), por_bloco)]


def test_nao_termina_em_palavra_que_puxa_a_proxima():
    for frase in ("olha o que aconteceu com o carro da polícia", "vamos fazer aquele assalto ao banco agora mesmo",
                  "entra no carro e acelera pra ponte do outro lado", "ele tava com a arma na mão e eu não vi"):
        blocos = _textos(frase)
        ruins = [b for b in blocos[:-1] if b.split()[-1].lower() in s5_legendas.LIGACAO]
        assert len(ruins) <= 1, blocos
        assert " ".join(blocos) == frase                                      # nenhuma palavra perdida


def test_nao_deixa_palavra_solta():
    for frase in ("quem chegou agora deixa o like", "um dois três quatro", "morri de rir com esse cara aqui"):
        assert all(len(b.split()) >= 2 for b in _textos(frase)), _textos(frase)


def test_limites_em_falas_sorteadas():
    rnd = random.Random(5)
    vocab = "a o de que carro polícia inacreditavelmente tiro atira muito extraordinário ele foi pra lá e bomba não".split()
    for _ in range(200):
        t, ws = 0.0, []
        for _ in range(rnd.randint(1, 30)):
            p = rnd.choice(vocab) + rnd.choice(["", "", "", "", ",", "."])
            ws.append({"p": p, "i": round(t, 3), "f": round(t + 0.2, 3)})
            t += 0.2 + rnd.choice([0.0, 0.05, 0.1, 0.5])
        bs = s5_legendas.blocos(ws, 3)
        assert sum(len(b["palavras"]) for b in bs) == len(ws)
        for b in bs:
            assert 1 <= len(b["palavras"]) <= 3 and (len(b["texto"]) <= 24 or len(b["palavras"]) == 1)
            assert b["fim"] > b["inicio"]
        for a, b in zip(bs, bs[1:]):
            assert a["fim"] <= b["inicio"] + 1e-9
            if b["inicio"] - a["inicio"] >= s5_legendas.NA_TELA:              # com espaço, fica meio segundo na tela
                assert a["fim"] - a["inicio"] >= s5_legendas.NA_TELA - 1e-6


def test_palavra_mascarada_continua_no_bloco():
    assert "p***" in " ".join(_textos("que p*** é essa?"))
    assert texto.limpar_palavra("p***")
