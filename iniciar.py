"""Liga o Sistema de Cortes no seu computador: python iniciar.py

Na primeira vez cria um ambiente (.venv) dentro desta pasta e instala o que
precisa (sem administrador, sem Docker). Depois abre http://localhost:3010.

    python iniciar.py              edita input/video.mp4 (ou roda a demonstração se não houver vídeo)
    python iniciar.py --demo       sempre a demonstração
    python iniciar.py --so-terminal  só no terminal, sem abrir a tela do sistema
    python iniciar.py --sem-som-real   não instala o earshot (sons mais simples, instalação menor)
    python iniciar.py --so-instalar    só instala (usado pelo instalar.bat) e não abre o sistema
    python iniciar.py --baixar-modelo  só baixa o modelo de transcrição (Whisper), para o 1º vídeo não esperar
"""
import hashlib
import os
import subprocess
import sys
import venv
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
VENV = RAIZ / ".venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _hash(*arquivos):
    h = hashlib.sha256()
    for a in arquivos:
        if a.exists():
            h.update(a.read_bytes())
    return h.hexdigest()[:16]


def _pip(*args):
    return subprocess.run([str(PY), "-m", "pip", "install", "--disable-pip-version-check", *args]).returncode == 0


def preparar(som_real=True):
    if sys.version_info < (3, 10):
        sys.exit("O Sistema de Cortes precisa do Python 3.10 ou mais novo. Baixe em https://www.python.org/downloads/ "
                 "(marque 'Add python.exe to PATH'; não precisa de administrador).")
    if not PY.exists():
        print("Criando o ambiente do sistema (.venv)…", flush=True)
        venv.create(VENV, with_pip=True)
    reqs = [RAIZ / "requirements.txt"] + ([RAIZ / "requirements-audio.txt"] if som_real else [])
    marca = VENV / ".instalado"
    atual = _hash(*reqs)
    if marca.exists() and marca.read_text().strip() == atual:
        return
    print("Instalando o que o sistema precisa (só na primeira vez, alguns minutos)…", flush=True)
    if not _pip("-r", str(RAIZ / "requirements.txt")):
        sys.exit("A instalação falhou. Veja a mensagem acima (internet? Python 64 bits?).")
    if som_real and not _pip("-r", str(RAIZ / "requirements-audio.txt")):
        print("Aviso: o earshot (sons mais reais) não instalou; o sistema usa os sons próprios.", flush=True)
    marca.write_text(atual)


def main():
    args = sys.argv[1:]
    som_real = "--sem-som-real" not in args
    args = [a for a in args if a != "--sem-som-real"]
    preparar(som_real)
    if "--so-instalar" in args:
        print("Instalação concluída.", flush=True)
        return
    if "--baixar-modelo" in args:
        modelo = os.environ.get("WHISPER_MODEL", "small")
        print(f"Baixando o modelo de transcrição ({modelo})…", flush=True)
        codigo = ("from faster_whisper import WhisperModel; "
                  f"WhisperModel({modelo!r}, device='cpu', compute_type='int8'); print('Modelo pronto.')")
        sys.exit(subprocess.call([str(PY), "-c", codigo]))
    if not any(a in args for a in ("--demo", "--entrada", "--etapas")) and not (RAIZ / "input" / "video.mp4").exists():
        projeto = RAIZ / "project.json"
        entrada = None
        if projeto.exists():
            import json
            entrada = (json.loads(projeto.read_text(encoding="utf-8")) or {}).get("entrada")
        if not entrada or not (RAIZ / entrada).exists():
            print("Nenhum vídeo em input/: abrindo a demonstração.", flush=True)
            args.append("--demo")
    os.chdir(RAIZ)
    sys.exit(subprocess.call([str(PY), "-m", "backend", *args]))


if __name__ == "__main__":
    main()
