"""Liga o Sistema de Cortes no seu computador: python iniciar.py

Na primeira vez cria um ambiente (.venv) dentro desta pasta e instala o que
precisa (sem administrador, sem Docker). Depois abre http://localhost:3010.

    python iniciar.py              abre o sistema na tela de "Novo vídeo" (sem demonstração)
    python iniciar.py --demo       sempre a demonstração
    python iniciar.py --so-terminal  só no terminal, sem abrir a tela do sistema
    python iniciar.py --com-som-real   instala também o earshot (~350 MB), para criar sons à parte pelo Claude Code
    python iniciar.py --so-instalar    só instala (usado pelo instalar.bat) e não abre o sistema
    python iniciar.py --baixar-modelo  só baixa o modelo de transcrição (Whisper), para o 1º vídeo não esperar
"""
import hashlib
import os
import shutil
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


PY_MAX = (3, 14)          # o mais novo com todas as peças prontas para Windows (o 3.15 ainda não tem o onnxruntime)


def _responde(*comando):
    try:
        return subprocess.run([*comando, "-c", "import pip"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _python_que_serve():
    """O comando do Python que cria o .venv: este mesmo ou, se ele for novo demais, outro já instalado no PC."""
    if sys.version_info[:2] <= PY_MAX:
        return [sys.executable]
    for menor in range(PY_MAX[1], 9, -1):
        comando = ["py", f"-3.{menor}"] if os.name == "nt" else [f"python3.{menor}"]
        if shutil.which(comando[0]) and _responde(*comando):
            return comando
    return [sys.executable]


def _criar_venv():
    python = _python_que_serve()
    if VENV.exists():                     # instalação pela metade, ou o Python que criou o .venv foi desinstalado
        shutil.rmtree(VENV, ignore_errors=True)
    if python == [sys.executable]:
        venv.create(VENV, with_pip=True)
    elif subprocess.run([*python, "-m", "venv", str(VENV)]).returncode:
        sys.exit("Não consegui criar o ambiente do sistema (.venv). Feche o programa, se ele estiver aberto, e tente de novo.")


def preparar(som_real=False):
    if sys.version_info < (3, 10):
        sys.exit("O Sistema de Cortes precisa do Python 3.10 ou mais novo. Baixe em https://www.python.org/downloads/ "
                 "(marque 'Add python.exe to PATH'; não precisa de administrador).")
    if not PY.exists() or not _responde(str(PY)):
        print("Criando o ambiente do sistema (.venv)…", flush=True)
        _criar_venv()
    reqs = [RAIZ / "requirements.txt"] + ([RAIZ / "requirements-audio.txt"] if som_real else [])
    marca = VENV / ".instalado"
    atual = _hash(*reqs)
    if marca.exists() and marca.read_text().strip() == atual:
        return
    print("Instalando o que o sistema precisa (só na primeira vez, alguns minutos)…", flush=True)
    if not _pip("-r", str(RAIZ / "requirements.txt")):
        novo = sys.version_info[:2] > PY_MAX
        sys.exit("A instalação falhou. " + (
            f"O seu Python {sys.version_info[0]}.{sys.version_info[1]} é novo demais para algumas peças do sistema: instale também o "
            "Python 3.12 (https://www.python.org/downloads/windows/) e abra de novo. Os dois podem ficar no computador."
            if novo else "Veja a mensagem acima (internet? Python 64 bits?)."))
    if som_real and not _pip("-r", str(RAIZ / "requirements-audio.txt")):
        print("Aviso: o earshot não instalou. Os cortes não precisam dele: os efeitos são do próprio sistema.", flush=True)
    marca.write_text(atual)


def ja_aberto(porta=3010):
    """True se o Sistema de Cortes já está no ar (ex.: a aba foi fechada, mas o programa não)."""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/estado", timeout=1.5) as r:  # nosec B310 - endereço local fixo
            return r.status == 200
    except OSError:
        return False


def main():
    args = sys.argv[1:]
    som_real = "--com-som-real" in args          # os efeitos dos cortes não precisam dele (backend/sonoplastia.py)
    args = [a for a in args if a not in ("--com-som-real", "--sem-som-real")]
    if not any(a in args for a in ("--so-instalar", "--baixar-modelo", "--so-terminal", "--headless", "--porta")) and ja_aberto():
        import webbrowser
        print("O Sistema de Cortes já está aberto: abrindo a tela no navegador.", flush=True)
        webbrowser.open("http://localhost:3010")
        return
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
    if not any(a in args for a in ("--demo", "--entrada", "--etapas", "--so-terminal", "--headless")):
        args.append("--nao-iniciar")        # abre direto na tela de "Novo vídeo", sem editar nada sozinho
    os.chdir(RAIZ)
    sys.exit(subprocess.call([str(PY), "-m", "backend", *args]))


if __name__ == "__main__":
    main()
