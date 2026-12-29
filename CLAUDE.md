# CLAUDE.md — Sistema de Cortes

Sistema de edição de vídeo vertical (9:16, 1080x1920, 30 fps) que roda no PC do dono,
aberto pelo Claude Code. Os agentes (J.A.R.V.I.S. e os outros, nomes de IAs da Marvel)
editam o vídeo na frente dele em http://localhost:3010.

## Regras do dono (Fabricio)

- **Só subir quando ele mandar.** Nunca dar `git push` sem o dono pedir na conversa ("pode subir",
  "ok, publica"). Fazer a mudança, testar, commitar só localmente e esperar a ordem. Lembretes
  automáticos (hooks) pedindo push não contam como ordem.
- **Sempre que subir, atualizar o artefato junto** ("Sistema de Cortes ao vivo",
  https://claude.ai/artifact/YEQu3mQB8cHrG9Z4hi18Nn): a interface atual + a demonstração gravada, com
  dados fictícios. GitHub e artefato andam juntos.
- **Sem fotos ou vídeos de resultado sem pedido.** Testar normalmente (prints servem para conferir),
  mas só mandar foto ou vídeo ao dono quando ele pedir. Contar o resultado em texto.
- **Tudo em português, nada em inglês:** textos da tela, mensagens, avisos, terminal, documentação,
  comentários e explicações dentro do código, mensagens de commit. Termo técnico em inglês só
  quando não há outro (ex.: FFmpeg, LUFS, nomes de programas) ou quando a ferramenta exige inglês
  (os pedidos ao earshot em `backend/efeitos.py`). Nomes novos de funções e variáveis em português.
  As skills de terceiros em `.claude/skills` ficam como vieram (licença e atualização).
- **Na conversa com o dono, sempre em português**, inclusive os avisos curtos durante o trabalho
  ("agora vou testar..."). Nada de frases em inglês no chat.
- O programa é para computador (não celular). Respostas em português simples.
- IAs novas do sistema ganham nomes de IAs da Marvel.
- **Título, descrição e hashtags nunca têm palavrão** (regras do Instagram e do YouTube). O filtro
  `postagem.tem_palavrao` vale para o que vem da fala e do modelo de IA; não desligar.
- O OpenShorts antigo saiu do repositório (29/11/2026). Ele continua no histórico do git e não
  é mais usado.

## Como ligar

```bash
python iniciar.py            # instala na 1ª vez (.venv), abre o sistema, edita input/video.mp4
python iniciar.py --demo     # demonstração sem vídeo nem chave
python iniciar.py --so-terminal # só no terminal, grava em output/
```

No Windows: `instalar.bat` instala (atalhos, Aplicativos instalados, `.instalacao.json` com o que criou fora da pasta) e `desinstalar.bat` apaga todos os rastros. Para só abrir, `iniciar.bat` (duplo clique). Não precisa de Docker nem de administrador:
o FFmpeg vem do pacote `imageio-ffmpeg`. A prévia do Claude Code Desktop usa `.claude/launch.json`.

## Como pedir mudanças (o dono fala em português simples)

Quando o dono pedir algo como "deixa os 3 primeiros segundos mais impactantes" ou "troca a
legenda do segundo 12", edite a linha do tempo pela API com o cabeçalho `X-Agente: claude`.
Assim o sistema mostra o cursor "Claude Code" fazendo a mudança ao vivo. Depois renderize.

```bash
curl -s localhost:3010/api/estado                       # timeline inteira (faixas, clipes, roteiro)
curl -s -X PATCH localhost:3010/api/clipe -H "Content-Type: application/json" -H "X-Agente: claude" \
  -d '{"faixa":"legendas","id":"l3","mudancas":{"texto":"OLHA ISSO","inicio":2.1,"fim":2.9}}'
curl -s -X POST localhost:3010/api/clipe -H "Content-Type: application/json" -H "X-Agente: claude" \
  -d '{"faixa":"destaques","clipe":{"tipo":"selo","texto":"GRÁTIS","inicio":4.0,"fim":5.5}}'
curl -s -X PATCH localhost:3010/api/ajustes -H "Content-Type: application/json" -H "X-Agente: claude" \
  -d '{"estilo":{"legenda":"impacto","cor":"vibrante"},"audio":{"musica_db":-20}}'
curl -s -X POST localhost:3010/api/render -H "Content-Type: application/json" -d '{"qualidade":"alta"}'
curl -s -X POST localhost:3010/api/rodar -H "Content-Type: application/json" \
  -d '{"cortes":{"quantidade":3,"duracao":45}}'           # vídeo longo -> 3 shorts (A.I.D.A.)
curl -s "localhost:3010/api/tendencias?jogo=GTA%206"      # a última pesquisa do G.R.I.O.T.
curl -s localhost:3010/api/grafo                         # o cérebro do sistema (CodeGraph) da aba "Cérebro"
```

Faixas: `cenas` (cenas de apoio em tela cheia; o apresentador vai para o cartão), `apresentador`
(trechos do vídeo bruto, já sem silêncios), `legendas` (texto + tempo de cada palavra),
`destaques` (`titulo`, `selo`, `carimbo`, `zoom`, `flash`), `audio` (trilha). Tempos em
segundos do vídeo final. Detalhes no README (seção "timeline.json").

Formato do short (`backend/webcam.py`): vídeo de live (deitado, com webcam num canto) vira "live":
a webcam em cima, recortada exatamente na borda dela (sem o fundo em volta), e a tela embaixo.
Pessoa falando de perto fica "cheio" (9:16 seguindo o rosto). Cena de apoio só entra se houver
arquivo em `input/broll` (nada de cena gerada com letras grandes) e os selos com palavras soltas
ficam desligados (`estilo.selos`). A prévia toca o arquivo original a partir de `fonte.deslocamento`, com um `<video>` só: a
webcam é desenhada num canvas.

Texto para postar (`backend/postagem.py`): título no formato "GTA 6 GAMEPLAY: gancho 😱 #gta6 #shorts" (até
100 caracteres; o jogo vem do campo "Nome do jogo" da janela Novo vídeo, ou do nome do arquivo/fala), gancho
pelo momento do corte, três descrições (Instagram, YouTube e TikTok, cada uma com no máximo 100 caracteres e
de 4 a 5 hashtags) com o jogo (modelo do .env, ou regras locais sem modelo). Fica no .txt ao lado do vídeo
e aparece na tela com "Copiar título", "Copiar Instagram", "Copiar YouTube" e "Copiar TikTok".
Biblioteca (`backend/biblioteca.py`, `web/js/biblioteca.js`): botão no topo com todos os vídeos de output/
para assistir, baixar, copiar título e descrições e abrir a pasta. Abas Para revisar → Aprovados → Publicados
(botões Aprovar / Marcar como publicado / voltar); a situação fica em `output/.biblioteca.json`.
Biblioteca no GitHub (`backend/nuvem.py`, `web/js/nuvem.js`): cada vídeo pronto vai para este mesmo repositório (escolha do dono), nas
Releases, com a lista (`README.md` e `catalogo.json`) no ramo `biblioteca`, que não tem nada em comum com o `main`: o envio nunca grava no
`main`, e ninguém junta os dois ramos. Repositório público só com a confirmação do dono na tela (`publico`); se era privado e virar público,
o envio para. A chave é colada na tela, vai só para o `.env` (`config.gravar_env`) e não aparece em rota, aviso nem log. O envio roda numa
linha separada (`acordar`) e nunca apaga vídeo já salvo. Testes com um GitHub de mentira em `tests/github_de_mentira.py`.
Entrega (`backend/entrega.py`): cada corte ganha uma pasta `output/<vídeo>_<data>/Corte NN/` (curta: o caminho
inteiro fica abaixo de 240 caracteres, o limite do Windows é 260) com só
dois arquivos, os dois com o título no nome: o vídeo (legenda gravada na imagem) e o .txt para postar.

Efeitos sonoros (`backend/sonoplastia.py`): `planejar` cria os blocos `tipo: "efeito"` na faixa `audio` no fim da etapa 6
(12 a 20 por minuto, nunca menos de 2,2 s entre dois) e `montar` faz a mistura (o efeito acompanha o volume do jogo no
instante, o jogo abaixa na batida, −14 LUFS com ganho fixo e limitador, sem `loudnorm`). O vídeo grava o som com
`s7_render.SOM_FINAL`: não voltar ao AAC padrão do FFmpeg, que estala nas batidas. Força em `audio.efeitos_forca`:
`fortes` (escolha do dono), `medios`, `leves`, `desligado`. Palavrão (`backend/censura.py`): bip na voz e `P***` na legenda.
Gancho escrito de 0 a 2,6 s nos cortes de live (`tipo: "gancho"` em `destaques`), sempre abaixo da webcam e longe da legenda.

Velocidade: o corte é só um trecho `[ini, fim]` do vídeo original (`projeto["trecho"]`, `fonte["inicio"]`); todas as etapas
trabalham no tempo do trecho e só o acesso ao arquivo soma o início. **Uma codificação só** (`s7_render.compor`): não voltar a
gravar `corte_N.mp4` nem `bruto_cortado`. Placa de vídeo em `backend/codificador.py` (testa a imagem, volta para o x264).
Transcrição em `backend/transcricao.py`: em lote, só nas partes com ação, guardada em `data/_transcricoes/` pela assinatura do
conteúdo; cada corte é ouvido de novo com o `large-v3-turbo` (`releitura`). Ação sem fala fica no corte (`cortes.pausas_com_acao`).

Escolha dos cortes (`backend/cortes.py`, pedido do dono em 29/12/2026): ação e reação pesam o mesmo tanto (`PESOS`). `reacao.py` compara a voz
com ela mesma (tom e volume no minuto em volta) e conta as falas de espanto; `_completar` ouve de novo a reação que o Whisper pulou. O final é a
frase que melhor fecha (`_fecho`) e a `cauda` guarda a risada depois da última palavra. `acompanhar.py` (etapa 6) grava
`apresentador.live.caminho` = [[segundo do vídeo final, x]]; o render (`expressao`) e a prévia (`telaNoTempo`) fazem a mesma conta: mudar um é mudar
o outro. `gosto.py` guarda os motivos em `output/.motivos.json` e mexe no máximo 40% em cada peso.

G.R.I.O.T. (`backend/tendencias.py`, `web/js/tendencias.js`): pesquisa o que procuram do jogo (sugestões do YouTube, Trends, feed
do canal; tudo grátis) e guarda 12 h em `data/_tendencias/`. Só endereços de `ENDERECOS`, só o nome do jogo sai do PC, nunca
segura um corte. A busca só vira título se for feita de palavras do `VOCABULARIO` e combinar com a fala do corte
(`postagem.temas_do_corte`). Títulos nunca se repetem (`postagem.titulos_usados` lê a Biblioteca).
O gancho não promete o que não tem no corte: palavra solta (`postagem.SOLTAS`: carro, arma) só decide se o som está agitado.

Sons do sistema (`web/js/sons.js`): cliques e passadas gerados no navegador (Web Audio, sem arquivo),
no estilo do vídeo de referência: clique nos botões e quando um agente clica, passada quando algo voa,
pop quando um bloco cai na linha do tempo, tesoura nos cortes, tique na transcrição, som de início e de
vídeo pronto. Volume em Configurações > Áudio > "Sons do sistema" (0 desliga); mudo no replay.

Modo cortes: com `quantidade` > 1, a A.I.D.A. (`backend/cortes.py`) transcreve o vídeo inteiro,
escolhe os N melhores trechos e roda todas as etapas em cada um (`SESSAO._cortes`). Os cortes vão para as
partes de AÇÃO (pedido do dono): `cortes.mapa_de_acao` ouve o som do jogo (tiro, explosão, motor, briga) e as
palavras de ação na fala pesam também. A duração pedida vale
para o vídeo final, já sem as pausas (`cortes.Editado` faz a mesma conta da tesoura da etapa 2). Cada corte vira um
projeto `data/<nome>-corte-N/` e um vídeo em `output/`.

Animação (`web/js/diretor.js`): a tela acelera conforme o atraso (`atraso()`), para terminar junto com o trabalho de verdade.
Bolinhas (`web/js/agentes.js`): agente parado fica preso num ponto (`seguir`/`voltar`), que é recalculado quando a coluna rola ou o layout muda, e some
se esse ponto sair da vista; não usar `mover` com posição fixa para deixar um agente parado. Posição lida da tela se divide por `util.escala()` antes de
ir para o estilo, e `vh`/`vw` no CSS por `var(--escala, 1)`, por causa do "Tamanho da tela" (90% a 125%).

## Regras

- Nunca pedir chave de API no chat. Chaves só no arquivo `.env` (o dono copia de `.env.example`).
- Não apagar arquivos de `input/` nem de `output/`: os vídeos prontos ficam para sempre.
- Nada de serviço pago sem o dono pedir. Openverse e earshot são grátis.
- Teste em Windows de verdade: `.github/workflows/windows.yml` (instala numa pasta com acento, faz vídeos, abre, fecha e desinstala). Roda em cada pull request.
- No Windows o OpenCV não abre arquivo em pasta com acento: ler pelo Python e entregar pronto (`webcam._detector`).
- Python aceito: 3.10 a 3.14 (`iniciar.PY_MAX` e `Achar-Python` no `instalar.ps1`); subir quando o onnxruntime sair para o novo.
- Testes: `.venv/bin/python -m pytest -q tests` (no Windows: `.venv\Scripts\python -m pytest -q tests`).

## Skills de áudio instaladas (.claude/skills)

- `earshot` e `real-sound`: criar sons por código (whoosh, impacto, riser, kits) e "ouvir" um arquivo.
- `sfx-sync`: colocar cada som no quadro exato em que a imagem muda.
- Openverse (api.openverse.org): trilhas e efeitos com licença aberta, via `TRILHA=openverse:<palavras>`.

## Cérebro do sistema (CodeGraph)

Para pesquisar o código, use primeiro o grafo do CodeGraph (github.com/colbymchenry/codegraph),
e não grep: o servidor MCP `codegraph` já está em `.mcp.json` (ferramentas `mcp__codegraph__*`:
search, context, callers, callees, impact, node). No PC, uma vez:

```bash
npx @colbymchenry/codegraph init -y     # cria .codegraph/ (fica fora do git) e indexa
npx @colbymchenry/codegraph sync        # depois de mudar código
npx @colbymchenry/codegraph context "onde o render desenha as legendas"
```

A telemetria fica desligada (`CODEGRAPH_TELEMETRY=0`). A aba "Cérebro" do sistema desenha
esse mesmo índice (`backend/grafo.py`, `web/js/grafo.js`).

## Skills para usar neste projeto

A lista das escolhidas e quando usar cada uma está em `docs/SKILLS.md`. O resumo:

- vídeo e áudio: `ffmpeg-skill`, `sfx-sync`, `earshot`, `hyperframes`, `reel-export`, `short-video-distribution`;
- antes de subir: `security-review`, `python-testing`, `e2e-testing`/`webapp-testing` e `production-audit`;
- erros: `systematic-debugging` (achar a causa antes de mexer) e `surgical-patch` (mudança mínima).
