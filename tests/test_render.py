"""Testes do render numa passada: som e imagem juntos, legenda no lugar, volta para o processador."""
import copy
import subprocess
import wave

import numpy as np
import pytest

from backend import codificador, estilos, ffmpeg, graficos, sintese, timeline
from backend.pipeline import s7_render

SR = 48000
BATIDAS = [2.0, 4.5, 7.25, 9.5, 12.0]                 # segundos do arquivo em que a tela pisca e o som estala


@pytest.fixture(scope="module")
def original(tmp_path_factory):
    """Vídeo de 14 s em 60 fps, com um clarão e um estalo exatamente no mesmo instante."""
    pasta = tmp_path_factory.mktemp("original")
    som = np.zeros((14 * SR, 2), dtype=np.float32)
    som += 0.002 * np.random.default_rng(1).standard_normal(som.shape).astype(np.float32)
    for b in BATIDAS:
        som[int(b * SR):int(b * SR) + 480] = 0.8
    sintese.salvar_wav(pasta / "som.wav", som, SR)
    pisca = "+".join(f"between(t,{b - 0.001},{b + 0.099})" for b in BATIDAS)
    ffmpeg.rodar(["-f", "lavfi", "-i", "color=black:s=640x360:r=60:d=14", "-i", pasta / "som.wav", "-vf",
                  f"drawbox=t=fill:color=white:enable='{pisca}'", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
                  "-b:a", "192k", "-pix_fmt", "yuv420p", pasta / "original.mp4"])
    return pasta / "original.mp4"


class _Ctx:
    def __init__(self, pasta):
        self.pasta, self.projeto = pasta, {}
        self.avisos = []

    def caminho(self, *partes):
        p = self.pasta.joinpath(*partes)
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def log(self, texto, nivel="info", agente=None):
        self.avisos.append(texto)

    def cancelado(self):
        return False

    def __getattr__(self, nome):
        return lambda *a, **k: None


def _timeline(original, inicio, regioes):
    info = ffmpeg.info(original)
    tl = timeline.novo_timeline(copy.deepcopy(timeline.PROJETO_PADRAO), {**info, "caminho": str(original), "inicio": inicio})
    regioes = [(s7_render.q(a), s7_render.q(b)) for a, b in regioes]
    tl["cortes"] = [list(r) for r in regioes]
    tl["projeto"]["duracao"] = round(sum(b - a for a, b in regioes), 3)
    tl["audio"]["efeitos_forca"] = "desligado"
    tl["estilo"]["barra_progresso"] = False
    tl["render"] = {"qualidade": "rapida"}
    timeline.faixa(tl, "apresentador")["clipes"] = timeline.Cortes(regioes).clipes()
    return tl


def _instantes(video):
    """(clarões, estalos) em segundos do vídeo pronto."""
    q = subprocess.run([ffmpeg.binario(), "-v", "error", "-i", str(video), "-vf", "scale=8:8,format=gray", "-f", "rawvideo", "-"],
                       capture_output=True).stdout
    claro = np.frombuffer(q, np.uint8).reshape(-1, 64).mean(axis=1) > 128
    a = subprocess.run([ffmpeg.binario(), "-v", "error", "-i", str(video), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True).stdout
    x = np.abs(np.frombuffer(a, np.float32))
    alto = np.convolve(x, np.ones(48) / 48, mode="same") > x.max() * 0.4
    sobe = lambda v: np.where(v & ~np.concatenate([[False], v[:-1]]))[0]          # noqa: E731
    cliques, ultimo = [], -1.0
    for i in sobe(alto) / SR:
        if i - ultimo > 0.2:
            cliques.append(i)
        ultimo = i
    return sobe(claro) / 30, np.array(cliques), claro.size


@pytest.mark.parametrize("inicio", [0.0, 1.37])
def test_som_e_imagem_juntos_no_corte_de_um_trecho_do_original(original, tmp_path, inicio):
    # o corte começa em 1,37 s do arquivo e tira duas pausas; as batidas de 2,0 / 7,25 / 12,0 ficam
    regioes = [(0.3, 1.9), (5.0, 7.0), (10.0, 11.5)] if inicio else [(1.0, 3.0), (6.4, 8.0), (11.5, 12.8)]
    tl = _timeline(original, inicio, regioes)
    ctx = _Ctx(tmp_path)
    som, _ = s7_render.mixar(ctx, tl)
    s7_render.compor(ctx, tl, [], som, tmp_path / "pronto.mp4")
    claroes, estalos, quadros = _instantes(tmp_path / "pronto.mp4")
    corte = timeline.Cortes(tl["cortes"])
    esperado = [corte.para_saida(b - inicio) for b in BATIDAS if corte.para_saida(b - inicio) is not None]
    assert len(esperado) == 3 == len(claroes) == len(estalos)
    um_quadro = 1 / 30 + 0.004
    assert np.abs(claroes - esperado).max() <= um_quadro
    assert np.abs(estalos - esperado).max() <= 0.012
    assert np.abs(claroes - estalos).max() <= um_quadro
    assert abs(quadros - round(tl["projeto"]["duracao"] * 30)) <= 1              # nenhum quadro perdido nem repetido


def test_a_faixa_da_legenda_tem_o_mesmo_desenho_da_tela_inteira():
    topo, alto = graficos.faixa_da_legenda()
    frases = (["OLHA", "ISSO"], ["EXTRAORDINARIAMENTE", "INCONSTITUCIONAL", "AGORA"], ["P***", "É", "ESSA?"])
    for preset in estilos.LEGENDAS:
        for palavras in frases:
            inteira = np.array(graficos.legenda(palavras, 1, preset, True, 1.14))
            assert inteira[:topo, :, 3].max() == 0 == inteira[topo + alto:, :, 3].max(), (preset, palavras)
            assert np.array_equal(np.array(graficos.legenda(palavras, 1, preset, True, 1.14, recorte=(topo, alto))),
                                  inteira[topo:topo + alto])


def test_as_camadas_juntas_dao_o_mesmo_quadro(original, tmp_path):
    from PIL import Image
    tl = _timeline(original, 0.0, [(0.0, 6.0)])
    timeline.faixa(tl, "legendas")["clipes"] = [{"id": "l1", "inicio": 0.5, "fim": 1.5, "texto": "OLHA ISSO", "palavras": [
        {"p": "OLHA", "i": 0.5, "f": 0.9}, {"p": "ISSO", "i": 0.9, "f": 1.5}]}]
    timeline.faixa(tl, "destaques")["clipes"] = [{"id": "x1", "tipo": "gancho", "inicio": 0.0, "fim": 2.6, "texto": "QUE FUGA\nINSANA",
                                                  "destaque": "INSANA", "y": 0.33, "escala": 1.3}]
    camadas, n = s7_render.gerar_sobreposicoes(_Ctx(tmp_path), tl, tmp_path / "sobre")
    assert len(camadas) == 2 and n >= 4
    junto = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    tamanho = 0
    for lista, x, y in camadas:
        nomes = [ln.split("'")[1] for ln in lista.read_text(encoding="utf-8").splitlines() if ln.startswith("file")]
        img = Image.open(lista.parent / nomes[-1])
        tamanho += img.width * img.height
        junto.alpha_composite(img, (x, y))
    indice = {"leg": {"l1": timeline.faixa(tl, "legendas")["clipes"][0]}, "fx": {"x1": timeline.faixa(tl, "destaques")["clipes"][0]}}
    inteiro = s7_render.desenhar_estado(tl, (("leg", "l1", 1, 1.0), ("titulo", "x1")), indice)
    assert np.array_equal(np.array(junto), np.array(inteiro))
    assert tamanho < 1080 * 1920 * 0.55                                           # e bem menos pixels para o FFmpeg juntar


def test_placa_que_falha_no_meio_volta_para_o_processador(original, tmp_path, monkeypatch):
    monkeypatch.setattr(codificador, "_arquivo", lambda: tmp_path / "codificador.json")
    monkeypatch.setattr(codificador, "testar", lambda placa: placa == "nvenc")    # passou no teste, mas falha de verdade
    assert codificador.escolher() == "nvenc"
    tl = _timeline(original, 0.0, [(1.0, 3.0)])
    ctx = _Ctx(tmp_path)
    som, _ = s7_render.mixar(ctx, tl)
    assert s7_render.compor(ctx, tl, [], som, tmp_path / "pronto.mp4") is None
    assert abs(ffmpeg.info(tmp_path / "pronto.mp4")["duracao"] - 2.0) < 0.1
    assert any("processador" in a for a in ctx.avisos)
    assert codificador.escolher() is None                                         # não insiste na placa que falhou


def test_codificador_pode_ser_desligado_e_o_teste_roda_uma_vez_so(tmp_path, monkeypatch):
    monkeypatch.setattr(codificador, "_arquivo", lambda: tmp_path / "codificador.json")
    vezes = []
    monkeypatch.setattr(codificador, "testar", lambda placa: vezes.append(placa) or False)
    monkeypatch.setenv("CODIFICADOR", "cpu")
    assert codificador.escolher() is None and not vezes
    monkeypatch.setenv("CODIFICADOR", "auto")
    assert codificador.escolher() is None and codificador.escolher() is None
    assert vezes == list(codificador.PLACAS)


def test_video_original_trocado_nao_gera_corte_errado(original, tmp_path):
    tl = _timeline(original, 0.0, [(1.0, 3.0)])
    tl["fontes"]["principal"]["assinatura"] = [123, 0]
    ctx = _Ctx(tmp_path)
    ctx.tl = tl
    with pytest.raises(ValueError, match="trocado"):
        s7_render.executar(ctx)


def test_o_som_do_trecho_tem_o_tamanho_certo(original, tmp_path):
    arq = ffmpeg.extrair_som(original, tmp_path / "t.wav", 16000, 1, 3.25, 4.0)
    with wave.open(str(arq)) as w:
        assert abs(w.getnframes() / w.getframerate() - 4.0) < 0.05


def test_o_som_gravado_no_video_nao_estala(tmp_path):
    """No modo padrão do AAC, as batidas fortes viravam estalos acima de 0 dB no vídeo pronto."""
    sr, dur = 48000, 12
    rnd = np.random.default_rng(3)
    x = rnd.normal(0, 0.05, (sr * dur, 2))
    for k in range(2, dur):                                                       # tiros, impactos e um bip, até −3 dB
        n = int(sr * 0.35)
        golpe = np.repeat(rnd.normal(0, 1, (n, 1)), 2, axis=1) * np.exp(-np.arange(n) / (sr * 0.03))[:, None]
        golpe += (np.sin(2 * np.pi * 55 * np.arange(n) / sr) * np.exp(-np.arange(n) / (sr * 0.1)))[:, None]
        x[k * sr:k * sr + n] += golpe
    x[sr:sr + sr // 2] = np.sin(2 * np.pi * 1000 * np.arange(sr // 2) / sr)[:, None] * 0.5
    x = (x * 0.708 / np.abs(x).max()).astype(np.float32)
    wav, m4a = tmp_path / "a.wav", tmp_path / "a.m4a"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    ffmpeg.rodar(["-i", wav, *s7_render.SOM_FINAL, m4a])
    cru = subprocess.run([ffmpeg.binario(), "-v", "error", "-i", str(m4a), "-f", "f32le", "-ac", "2", "-"], capture_output=True, check=True).stdout
    y = np.frombuffer(cru, np.float32).reshape(-1, 2)[:len(x)]
    assert np.abs(y).max() < 0.95                                                 # nunca passa de 0 dB
    assert np.abs(y - x[:len(y)]).max() < 0.25                                    # no modo padrão passa de 0,35
