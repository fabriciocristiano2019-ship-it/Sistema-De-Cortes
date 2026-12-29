# Sistema de Cortes

Edição de vídeo vertical (9:16, 1080×1920, 30 fps) feita por agentes de IA **na sua frente**:
você joga um vídeo bruto e vê os agentes trabalhando. Eles:

- ouvem o áudio e transcrevem;
- cortam os silêncios com a tesoura;
- separam o roteiro por assunto;
- pegam cada cena da pasta de cenas de apoio e arrastam para a linha do tempo;
- colocam legendas, o gancho na tela, trilha e efeitos sonoros;
- pesquisam o que está em alta e escrevem título, descrição e hashtags;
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
  - apaga os atalhos, o registro em Aplicativos, os modelos de transcrição baixados e o cache do earshot;
  - se foi ele que instalou o Python, pergunta se quer tirar o Python também;
  - por último, apaga a pasta inteira do sistema.

## Ligar

1. Instale o **Python 3.12** ([python.org](https://www.python.org/downloads/windows/)). Serve do 3.10 ao 3.14; o 3.15 ainda não tem todas as peças para Windows. No Windows, marque *Add python.exe to PATH*. Não precisa de administrador.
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

1. A **A.I.D.A.** ouve o som inteiro e marca onde tem ação (tiro, explosão, motor, briga) e onde a voz de quem joga sai do normal (grito, susto, risada alta). O Whisper transcreve só essas partes e ouve de novo as reações que tiver pulado.
2. Ela dá nota a cada trecho e escolhe os melhores, sem repetir trecho. Ação e reação ("meu Deus", "que isso", "bizarro") pesam o mesmo tanto; depois vêm um começo que já abre no momento forte, um final que espera o desfecho e a fala corrida. Para fechar bem a cena, o corte pode ter de 93% a 115% do tempo pedido.
3. Cada corte passa por todas as etapas, um de cada vez, na sua frente. O tiroteio sem fala fica no corte; só sai o silêncio de verdade.
4. No formato live, o recorte do jogo acompanha a ação quando ela vai para o lado da tela (`"seguir_acao": false` em `estilo`, no `project.json`, desliga).
5. O que você **aprova na Biblioteca** ensina a escolha: a partir de 3 aprovados em rodadas em que outros cortes ficaram para trás, as características dos aprovados pesam um pouco mais. O terminal mostra o que ele aprendeu. Só valem cortes feitos a partir desta versão.
6. Cada corte ganha a pasta `output/<vídeo>_<data>/Corte NN/`, com o vídeo e o `.txt` para postar. A **Biblioteca** mostra todos.

No terminal: `python iniciar.py --cortes 3 --duracao 45`.

O que deixa rápido:

- cada corte é codificado uma vez só, direto do vídeo original;
- se o PC tem placa NVIDIA, Intel ou AMD, ela codifica o vídeo. O sistema testa a placa antes e, se ela falhar, usa o processador;
- o que já foi transcrito fica guardado: tirar mais cortes do mesmo vídeo não ouve tudo de novo;
- com placa NVIDIA, `WHISPER_DEVICE=cuda` no `.env` acelera a transcrição.

## Configurações e tela cheia

O botão de engrenagem, no topo, abre as **Configurações**:

- **Áudio:** volume da prévia e volume final do vídeo (-14 LUFS para YouTube, TikTok e Reels; -16 para podcast; -11 bem alto), força dos efeitos (fortes, médios, leves ou desligado) e bip no palavrão.
- **Tela:** tela cheia, luzes RGB (ligadas, suaves ou desligadas), tamanho da tela (90 a 125%) e velocidade das animações.
- **Edição:** idioma dos vídeos, precisão da transcrição, segunda leitura de cada corte (legenda mais certa) e pesquisa do que está em alta.
- **Pastas:** abre, no seu PC, a pasta dos vídeos prontos, a de entrada, a de cenas de apoio e a de trilhas.

A tela cheia também liga e desliga com o botão ao lado da engrenagem ou com a tecla **F**.

## Tendências (G.R.I.O.T.)

O **G.R.I.O.T.** pesquisa o que as pessoas estão digitando no YouTube do Brasil sobre o jogo e transforma em título, descrição e hashtags.

- **Sozinho:** ele pesquisa no começo da edição, sem ninguém esperar. Se uma busca em alta combina com o que é falado no corte, ela entra no título: `GTA 6 GAMEPLAY: FUGA DA POLÍCIA SEM FREIO 🔥 #gta6 #shorts`. Nenhum título se repete.
- **No botão Tendências:** os temas em alta com texto pronto para cada rede, títulos por tipo de momento, hashtags e, se você colar o link, os vídeos do seu canal que mais renderam.
- **O que ele nunca usa:** palavrão, nome de outro criador, vazamento, pirataria e tema que não aparece no corte. O [YouTube pode remover vídeo com hashtag enganosa](https://support.google.com/youtube/answer/6390658?hl=pt-BR).
- **Privacidade:** só o nome do jogo (e o link do canal, se você colar) sai do computador. Dá para desligar em Configurações > Edição.
- **Opcional:** uma chave grátis do YouTube em `YOUTUBE_API_KEY`, no `.env`, mostra também os Shorts mais vistos da semana e quais vídeos do canal estão com restrição de idade.

Título e hashtag não resolvem **restrição de idade**: vídeo restrito não aparece para menor de 18 nem para quem está sem conta ([regra do YouTube](https://support.google.com/youtube/answer/2802167?hl=pt-BR)). Confira no YouTube Studio, em Conteúdo, com o filtro Restrição de idade.

## Biblioteca salva no GitHub

Cada vídeo pronto pode ir sozinho para este mesmo repositório, no seu GitHub, com o título e as descrições. Dá para baixar e copiar os textos pelo celular.

Configure uma vez, em **Biblioteca > Salvar no GitHub**:

1. **Criar a chave:** em *Repository access*, escolha *Only select repositories* e marque `Sistema-De-Cortes`. Clique em *Generate token* e copie.
2. Cole a chave no programa e clique em **Ligar**.
3. Se o repositório estiver **público**, o programa avisa: qualquer pessoa pode ver e baixar os vídeos, até os que você ainda não aprovou. Você escolhe entre deixar privado (*Settings > Danger Zone > Change visibility*) e salvar assim mesmo.

Como funciona:

- Os vídeos ficam nas *Releases* e a lista fica no ramo `biblioteca`. Os arquivos do programa, no `main`, nunca são mexidos.
- O envio roda em segundo plano e nunca segura um corte. Se a internet cair ou o programa fechar, ele continua depois.
- Os vídeos que já estavam na Biblioteca também vão. A demonstração não vai.
- Aprovar ou marcar como publicado muda a lista no GitHub também.
- Nenhum vídeo salvo é apagado do GitHub. Vídeo refeito entra com outro nome.
- Se o repositório era privado e virar público, o envio para e a Biblioteca avisa.
- A chave fica só no `.env` deste computador e vale por um ano. Ela pode gravar neste repositório, inclusive no programa, então não mande para ninguém. Quando vencer, a Biblioteca avisa: crie outra em **Trocar a chave**.
- As *Releases* aceitam até 2 GB por arquivo e não têm limite de total ([regra do GitHub](https://docs.github.com/pt/repositories/releasing-projects-on-github/about-releases)). Uso muito acima do normal pode ser limitado por eles, então guarde também a pasta `output`.
- Para usar outro repositório, preencha `GITHUB_BIBLIOTECA_REPO` no `.env`.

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
- **Gancho escrito:** em corte de live, a frase do título aparece nos primeiros 2,6 s, logo abaixo da webcam.
- **Legenda curta:** poucas palavras por vez, em maiúsculas, com a palavra falada acesa. O bloco não termina em "de", "que" ou "o" e fica pelo menos meio segundo na tela.
- **Palavrão:** bip na voz e `P***` na legenda.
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

- `CODIFICADOR`: `auto` por padrão (usa a placa de vídeo se ela passar no teste). `cpu` desliga a placa.
- `YOUTUBE_API_KEY` e `TENDENCIAS`: veja [Tendências](#tendências-griot).

## Som

A VISION coloca de 12 a 20 efeitos por minuto (`backend/sonoplastia.py`): impacto na abertura, passada em cada zoom, subida de tensão e impacto no auge da ação, estalo na palavra forte. O volume de cada um acompanha o som do jogo naquele instante, e o jogo abaixa por um momento na batida. Os efeitos aparecem na linha do tempo e tocam na prévia.

Os sons são feitos por código, sem internet (`backend/sintese.py`). Com `python iniciar.py --com-som-real`, o sistema instala também o **earshot**, para criar outros sons pelo Claude Code.

As skills de áudio para o Claude Code estão em `.claude/skills`: `earshot`, `real-sound` e `sfx-sync`. Veja `.claude/skills/LEIA-ME.md`.

## timeline.json

Cada projeto tem uma pasta `data/<projeto>/` com:

- `timeline.json`: a edição, usada pela prévia e pelo render;
- `events.jsonl`: tudo o que os agentes fizeram, usado pelo "Rever a edição";
- a mídia de trabalho.

Um exemplo (com as listas compridas encurtadas) está em `docs/timeline.exemplo.json`. O resumo:

```text
projeto       nome, largura 1080, altura 1920, fps 30, duracao (s do vídeo final)
fontes        principal (o original; inicio = segundo em que o corte começa nele), broll[], musica
transcricao   palavras[{p, i, f}] no tempo do bruto, regioes_fala
roteiro       titulo (abertura), secoes[{id, titulo, inicio, fim, palavras_chave, enfase}]
cortes        [[ini, fim], ...] trechos do bruto que ficam (o resto era silêncio)
faixas        cenas | apresentador | legendas | destaques | audio  → clipes[{id, inicio, fim, ...}]
estilo, audio ajustes do painel da direita (audio.bips = [[ini, fim], ...] dos palavrões)
postagem      titulo, gancho, instagram, youtube, tiktok, hashtags
conferencia   as checagens antes do render
```

Os tempos dos clipes são no vídeo final. O clipe `apresentador` guarda também o `fonte_in`, que é o ponto do bruto de onde ele sai.

A API é usada pelo Claude Code quando você pede uma mudança no chat. Com o cabeçalho `X-Agente: claude`, o sistema mostra o cursor do Claude fazendo a mudança. Os exemplos estão no `CLAUDE.md`.

## Estrutura

```text
backend/            servidor (FastAPI) e etapas
  pipeline/         s1_audio … s7_render: uma etapa por arquivo, um agente cada
  graficos.py       legendas, selos, carimbos e título (Pillow)
  cortes.py         A.I.D.A.: escolhe os trechos do vídeo longo
  reacao.py         acha a reação de quem joga, na voz e na fala
  acompanhar.py     o recorte do jogo vai atrás da ação
  gosto.py          aprende com os cortes aprovados na Biblioteca
  transcricao.py    Whisper em lote, só onde interessa, guardando o que já ouviu
  codificador.py    placa de vídeo ou processador
  sonoplastia.py    onde entra cada efeito sonoro, mixagem e volume final
  censura.py        bip e *** no palavrão
  postagem.py       título, descrições e hashtags
  tendencias.py     G.R.I.O.T.: o que está em alta
  biblioteca.py     os vídeos prontos de output/, com os textos e a situação
  nuvem.py          salva a Biblioteca no GitHub, no ramo biblioteca
  efeitos.py        earshot (opcional) e Openverse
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
- **Vídeo de celular (HEVC/.mov) na prévia**: o navegador não toca HEVC, então o sistema faz uma cópia leve só para a prévia (cortes de até 15 minutos). O vídeo final sai do original.
