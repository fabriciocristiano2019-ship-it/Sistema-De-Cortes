"""Faz vídeos de verdade no Windows: a demonstração, um vídeo de 1 hora (gerado aqui) e uma transcrição curta."""
import os
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from backend import biblioteca, codificador, ffmpeg, transcricao  # noqa: E402

# sem isto a mensagem de erro no Windows sai trocada
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
FALAS = ["Olha isso, o policial atirou no meio da rua!", "Corre, corre, a viatura capotou na ponte!",
         "Ninguém percebeu que ele escondeu a arma.", "Mano, esse carro explodiu bem na minha frente!",
         "Agora eu vou fugir pela praia com a moto nova.", "Será que dá tempo de roubar o banco?"]


def tempo(s):
    return f"{int(s) // 3600:02d}:{int(s) % 3600 // 60:02d}:{int(s) % 60:02d},000"


def sistema(nome, *args):
    """Roda o sistema com a saída num arquivo, como acontece sem janela. Falha se não terminar bem."""
    t0 = time.time()
    log = Path(os.environ.get("RUNNER_TEMP", RAIZ / "data")) / f"{nome}.log"
    with open(log, "wb") as f:
        r = subprocess.run([sys.executable, "-m", "backend", "--so-terminal", *args], cwd=RAIZ, stdout=f, stderr=f)
    print(f"== {nome}: saída {r.returncode} em {time.time() - t0:.0f} s", flush=True)
    if r.returncode:
        print(log.read_text(encoding="utf-8", errors="replace")[-4000:].encode("ascii", "replace").decode())
        sys.exit(1)


def main():
    sistema("demonstracao", "--demo")

    longo = RAIZ / "input" / "video.mp4"
    ffmpeg.rodar(["-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=30", "-c:v", "libx264", "-preset", "ultrafast",
                  "-pix_fmt", "yuv420p", longo.with_name("base.mp4")])
    ffmpeg.rodar(["-stream_loop", "-1", "-i", longo.with_name("base.mp4"), "-f", "lavfi", "-i",
                  "anoisesrc=r=48000:a=0.05:d=3600", "-t", "3600", "-c:v", "copy", "-c:a", "aac", longo])
    blocos = [f"{k + 1}\n{tempo(k * 5 + 1)} --> {tempo(k * 5 + 5)}\n{FALAS[k * 7 % 6 if k % 5 else k % 6]}\n" for k in range(715)]
    longo.with_suffix(".srt").write_text("\n".join(blocos), encoding="utf-8")
    sistema("uma-hora", "--cortes", "3", "--duracao", "30")
    prontos = [v for v in biblioteca.listar() if v["corte"]]
    assert len(prontos) == 3, prontos
    for v in prontos:
        i = ffmpeg.info(RAIZ / "output" / v["chave"])
        assert (i["largura"], i["altura"], i["tem_audio"]) == (1080, 1920, True) and 20 < i["duracao"] < 42, i
    print("Três cortes do vídeo de 1 hora conferidos.")

    # o modelo fica na pasta do usuário, que pode ter acento (C:\\Users\\Fabrício)
    os.environ["HF_HOME"] = str(Path(os.environ["RUNNER_TEMP"]) / "Fabrício")
    # o Whisper de verdade (modelo pequeno) ouvindo a voz do próprio Windows
    wav = Path(os.environ["RUNNER_TEMP"]) / "voz.wav"
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Add-Type -AssemblyName System.Speech; $v = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                    f"$v.SetOutputToWaveFile('{wav}'); $v.Speak('The police car crashed on the bridge and the bank exploded.'); $v.Dispose()"],
                   check=True)
    som = wav.with_name("voz16.wav")
    ffmpeg.extrair_som(wav, som)
    palavras, idioma, _ = transcricao.ouvir_janelas(som, [(0.0, ffmpeg.info(som)["duracao"])], "en", "tiny")
    texto = " ".join(p["p"] for p in palavras).lower()
    assert "police" in texto and "bank" in texto, texto
    print("Transcrição conferida:", texto)
    print("Codificador escolhido:", codificador.escolher() or "processador")
    ffmpeg.rodar(["-ss", "0", "-t", "20", "-i", longo, "-c", "copy", Path(os.environ["RUNNER_TEMP"]) / "curto.mp4"])


if __name__ == "__main__":
    main()
