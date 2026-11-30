# Sistema de Cortes

Edição de vídeo vertical (9:16, 1080×1920, 30 fps) feita por agentes de IA **na sua frente**:
você joga um vídeo bruto e vê os agentes trabalhando. Eles:

- ouvem o áudio e transcrevem;
- cortam os silêncios com a tesoura;
- separam o roteiro por assunto;
- pegam cada cena da pasta de cenas de apoio e arrastam para a linha do tempo;
- colocam legendas, selos, trilha e efeitos;
- renderizam o .mp4 contando quadro a quadro.

Roda no seu computador, aberto pelo Claude Code ou com dois cliques. Não precisa de GitHub, Docker nem administrador.

## Instalar e desinstalar no Windows

- **Instalar:** dois cliques em **`instalar.bat`**. Ele acha o Python (ou oferece instalar o Python 3.12 só para o seu usuário), instala o sistema, oferece baixar já o modelo de transcrição, cria os atalhos na Área de Trabalho e no Menu Iniciar com o ícone do sistema e registra o programa em **Configurações > Aplicativos**. Não precisa de administrador.
- **Abrir:** pelo atalho **Sistema de Cortes** (Área de Trabalho ou Menu Iniciar). Ele abre **sem a janela preta do cmd** (`abrir.vbs`) e já mostra a tela de **Novo vídeo**. Se o programa já estiver aberto, o atalho só traz a tela de volta.
- **Fechar:** botão de desligar, no canto de cima à direita. Fechar só a aba do navegador deixa o programa ligado por trás.
- **Algo deu errado?** Abra o `iniciar.bat`: ele mostra as mensagens na janela.
- **Desinstalar:** dois cliques em **`desinstalar.bat`**, ou "Desinstalar Sistema de Cortes" no Menu Iniciar, ou em Configurações > Aplicativos. Ele:
  - fecha o sistema se estiver aberto;
  - oferece guardar os seus vídeos (prontos e enviados) em **Vídeos\Sistema de Cortes**;
  - apaga os atalhos, o registro em Aplicativos, o modelo de transcrição baixado e o cache do earshot;
  - se foi ele que instalou o Python, pergunta se quer tirar o Python também;
  - por último, apaga a pasta inteira do sistema.

## Ligar

1. Instale o **Python 3.10 ou mais novo** ([python.org](https://www.python.org/downloads/)). No Windows, marque *Add python.exe to PATH*. Não precisa de administrador.
2. Abra a pasta do sistema:
   - **No Claude Code:** peça "liga o sistema".
   - **No Windows:** dê dois cliques em `iniciar.bat`.
   - **No terminal:** rode `python iniciar.py`.
3. O navegador abre em **http://localhost:3010**.

Na primeira vez ele cria a pasta `.venv` e instala as dependências. Isso leva alguns minutos e é só uma vez. O primeiro vídeo também baixa o modelo do Whisper.

Sem vídeo em `input/`, ele abre a **demonstração**: um apresentador animado, com voz, cenas e trilha gerados na hora. Assim você vê tudo funcionando sem nenhuma chave de API.

```bash
python iniciar.py --demo        # demonstração
python iniciar.py --so-terminal # só no terminal; o vídeo vai para output/
python iniciar.py --porta 3011  # outra porta
```

## Usar com o seu vídeo

Para dar o vídeo ao sistema:

- arraste o vídeo para a prévia do sistema; ou
- clique em **Novo vídeo**; ou
- salve o arquivo como `input/video.mp4`.

Pastas de apoio (todas opcionais):

| Pasta | O que colocar |
|---|---|
| `input/broll/` | Cenas para cobrir a fala (vídeos ou imagens). **O nome do arquivo é a etiqueta**: `relogio-tempo-horas.mp4` entra quando alguém fala "horas". |
| `input/music/` | A trilha. Sem nada aqui, o sistema compõe uma na hora (90 BPM, livre de direitos). |
| `input/video.srt` | Uma legenda pronta, se você tiver. Ela substitui a transcrição. |

O vídeo pronto vai para `output/nome-do-projeto_data-hora.mp4`. Nada é sobrescrito.

## A tela

- **Esquerda:** as 7 etapas com o estado ao vivo e os detalhes de cada uma. Embaixo, o **Código** que o agente está "escrevendo" e o **Terminal** com o log e "Renderizando quadro X / Y".
- **Centro:** a prévia 9:16, montada ao vivo. Mostra o apresentador enquadrado no rosto, as cenas com o apresentador no cartão, as legendas com a palavra falada acesa, os selos, o carimbo, o título e a barra de progresso. Tem botões para ligar e desligar cada camada, play, busca e lista de assuntos.
- **Direita:** a onda da voz e da trilha, a mixagem (voz, trilha, efeitos, trilha abaixando na fala, normalização), o estilo das legendas e da cor, e a exportação com a conferência.
- **Embaixo:** a linha do tempo, com régua, capítulos e 5 faixas coloridas: Vídeo/Cenas, Apresentador, Legendas, Destaques e Música/Áudio. Ela tem zoom (Ctrl + roda do mouse) e agulha sincronizada. **Clique num bloco** para mudar o texto ou o tempo e renderizar de novo.
- **Rever a edição** repete tudo do começo, do jeito que aconteceu. **1× 2× 4×** e **Pular** controlam a velocidade das animações.

### Os agentes (nomes de IAs da Marvel)

| Agente | Etapa | Faixa |
|---|---|---|
| J.A.R.V.I.S. | Orquestra tudo | — |
| F.R.I.D.A.Y. | Áudio e transcrição (faster-whisper) | — |
| K.A.R.E.N. | Roteiro por assunto, cortes de silêncio | Apresentador |
| E.D.I.T.H. | Cenas de apoio | Vídeo / Cenas |
| VERONICA | Trilha (abaixando na fala), volume, efeitos sonoros | Música / Áudio |
| JOCASTA | Legendas sincronizadas | Legendas |
| VISION | Montagem: título, zoom, selos, carimbo, flash, conferência | Destaques |
| H.E.R.B.I.E. | Renderização FFmpeg (1080×1920, 30 fps, loudnorm −14 LUFS) | — |

Tudo o que aparece na tela vem das etapas de verdade. Cada agente publica um evento, por exemplo "E.D.I.T.H. colocou esta cena aos 12,4 s". A página anima esse evento: a esfera voa até o item, pega e solta na linha do tempo. Nada é encenado.

## Vídeo longo → vários cortes

Para tirar vários vídeos curtos de um vídeo longo (uma live ou um podcast de 1 ou 2 horas, por
exemplo), basta subir o vídeo (**Novo vídeo** ou arrastar para a prévia). Abre uma janela com as opções:

- **Quantos vídeos:** vídeo inteiro, 3, 6, 10, 15, 20, 30 ou outro número de 1 a 30.
- **Duração de cada corte:** 30, 45, 60 ou 90 s.

Clique em **Começar**. As mesmas opções ficam no painel **Vídeo longo → cortes**, à direita, para
editar de novo o vídeo que já está no sistema.

1. A **A.I.D.A.** ouve o vídeo inteiro uma vez (Whisper).
2. Ela dá nota a cada trecho e escolhe os melhores, sem repetir trecho. A nota considera fala corrida, palavras fortes, os assuntos que mais aparecem, um começo que prende (pergunta, número, "você") e um final que fecha a frase.
3. Cada corte passa por todas as etapas, um de cada vez, na sua frente.
4. Os vídeos ficam em `output/` (`nome-corte-1_…mp4`, `nome-corte-2_…mp4`…). A lista no painel tem o link de cada um.

No terminal: `python iniciar.py --cortes 3 --duracao 45`.

Num vídeo longo, a parte demorada é ouvir o vídeo todo (transcrição). No modelo `small`, em CPU,
uma hora de vídeo leva em torno de 10 a 30 minutos, dependendo do PC. Uma placa NVIDIA
(`WHISPER_DEVICE=cuda`) deixa bem mais rápido. Depois disso, cada corte leva cerca de 1 a 2 minutos.

## Configurações e tela cheia

O botão de engrenagem, no topo, abre as **Configurações**:

- **Áudio:** volume da prévia e volume final do vídeo (-14 LUFS para YouTube, TikTok e Reels; -16 para podcast; -11 bem alto).
- **Tela:** tela cheia, luzes RGB (ligadas, suaves ou desligadas), tamanho da tela (90 a 125%) e velocidade das animações.
- **Edição:** idioma dos vídeos e precisão da transcrição (rápida, melhor ou máxima).
- **Pastas:** abre, no seu PC, a pasta dos vídeos prontos, a de entrada, a de cenas de apoio e a de trilhas.

A tela cheia também liga e desliga com o botão ao lado da engrenagem ou com a tecla **F**.

## Cérebro do sistema

O botão **Cérebro**, no topo, abre o mapa do código do sistema: uma esfera girando, com uma bolinha
para cada arquivo, classe ou função e uma linha para cada chamada ou import. A cor indica a parte do
sistema. Arraste para girar, use a roda do mouse para aproximar, clique numa bolinha para ver as
ligações dela, e procure pelo nome.

O mapa vem do CodeGraph (`.codegraph/codegraph.db`). **Atualizar cérebro** roda o CodeGraph de novo
(precisa do Node.js). Ele mostra só as peças do nosso sistema, com nomes em português (as skills de terceiros ficam de fora). Sem CodeGraph, o sistema monta o mapa sozinho, lendo os próprios arquivos.

## O olhar de editor profissional

O sistema edita seguindo as regras de um editor de shorts (`backend/editor.py`):

- **Gancho nos 3 primeiros segundos:** a saudação do começo ("E aí pessoal, tudo bem?") sai e o vídeo abre direto no conteúdo.
- **Sem vícios de fala:** "hum", "ahn", "éé" e pausas acima de 0,35 s viram corte seco.
- **Ritmo:** zoom alternado em cada corte seco (esconde o pulo da imagem), zoom em cada assunto novo, cenas de apoio e selos. Nenhum trecho fica mais de 4,5 s sem mudar a imagem.
- **Legenda curta:** poucas palavras por vez, em maiúsculas, com a palavra falada acesa.
- **Duração de short:** o ideal é até 60 s.
- **Final fechado:** o vídeo termina numa frase completa.
- **Áudio:** voz na frente, trilha baixa que abaixa na fala, -14 LUFS.

A conferência, antes de renderizar, mostra cada regra com ✓ ou com o que falta.
No modo cortes, a A.I.D.A. também evita abrir um corte com saudação ou com vícios de fala.

## Configuração (`.env`)

Copie `.env.example` para `.env`. Nada é obrigatório.

- `LLM_PROVIDER` (`none`, `anthropic`, `gemini`, `openai` ou `ollama`), com a chave correspondente. Sem modelo, o roteiro usa uma heurística local. Com modelo, os títulos dos assuntos, a abertura e as ênfases ficam melhores.
- `WHISPER_MODEL`: `small` por padrão. `medium` ou `large-v3` são melhores, porém mais lentos.
- `TRILHA=openverse:lofi chill beat`: busca uma trilha aberta no [Openverse](https://openverse.org) e grava os créditos num `.txt` ao lado do vídeo.

## Som

Os efeitos (whoosh na troca de cena, pop nos selos, impacto no carimbo, riser antes da chamada final) vêm do **earshot**. Ele faz sons realistas por código, sem internet. Sem o earshot, o sistema usa os sons próprios.

As skills de áudio para o Claude Code estão em `.claude/skills`: `earshot`, `real-sound` e `sfx-sync`. Veja `.claude/skills/LEIA-ME.md`.

## timeline.json

Cada projeto tem uma pasta `data/<projeto>/` com:

- `timeline.json`: a edição, usada pela prévia e pelo render;
- `events.jsonl`: tudo o que os agentes fizeram, usado pelo "Rever a edição";
- a mídia de trabalho.

O exemplo completo está em `docs/timeline.exemplo.json`. O resumo:

```text
projeto       nome, largura 1080, altura 1920, fps 30, duracao (s do vídeo final)
fontes        principal (o bruto), broll[], musica, sfx
transcricao   palavras[{p, i, f}] no tempo do bruto, regioes_fala
roteiro       titulo (abertura), secoes[{id, titulo, inicio, fim, palavras_chave, enfase}]
cortes        [[ini, fim], ...] trechos do bruto que ficam (o resto era silêncio)
faixas        cenas | apresentador | legendas | destaques | audio  → clipes[{id, inicio, fim, ...}]
estilo, audio ajustes do painel da direita
conferencia   as checagens antes do render
```

Os tempos dos clipes são no vídeo final. O clipe `apresentador` guarda também o `fonte_in`, que é o ponto do bruto de onde ele sai.

A API é usada pelo Claude Code quando você pede uma mudança no chat. Com o cabeçalho `X-Agente: claude`, o sistema mostra o cursor do Claude fazendo a mudança. Os exemplos estão no `CLAUDE.md`.

## Estrutura

```text
backend/            servidor (FastAPI) e etapas
  pipeline/         s1_audio … s7_render: uma etapa por arquivo, um agente cada
  graficos.py       legendas, selos, carimbos e título (Pillow)
  efeitos.py        earshot, Openverse, síntese
  demo.py           mídia da demonstração
web/                a interface: HTML, CSS e JS puro, sem build
input/  output/  data/
tests/              pytest (inclui um render real da demonstração)
```

## Testes

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q tests
```

No Windows, troque `.venv/bin/python` por `.venv\Scripts\python`.

## Problemas comuns

- **"Python não encontrado"**: instale pelo python.org com *Add to PATH* marcado e abra o terminal de novo.
- **A primeira transcrição demora**: é o download do modelo do Whisper (cerca de 460 MB no `small`). Depois fica no cache.
- **Porta ocupada**: `python iniciar.py --porta 3011`.
- **Vídeo de celular (HEVC/.mov) não aparece na prévia**: o render funciona normalmente. Só o navegador não toca HEVC. Converta para H.264 ou veja o resultado em "Ver render final".
