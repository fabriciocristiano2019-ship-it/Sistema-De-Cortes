# Skills do Sistema de Cortes

Levantamento de 29/11/2026: **809 skills** instaladas (as do projeto, as da conta do dono e as
dos plugins). A primeira parte lista as que eu escolhi para este sistema e quando usar
cada uma. A segunda lista as skills que ficam dentro do projeto. O catálogo completo (com as skills pessoais da
conta) fica só com o dono, fora do repositório.

## As escolhidas para o Sistema de Cortes

### Vídeo e áudio (o coração do sistema)

| Skill | Onde fica | Para que usamos aqui |
|---|---|---|
| `ffmpeg-skill` | projeto | Conferir e corrigir cortes, formatos, volume (-14 LUFS) e exportação dos vídeos |
| `sfx-sync` | projeto | Regra de colocar cada efeito sonoro no quadro exato da troca de cena |
| `earshot` e `real-sound` | projeto | Criar e "ouvir" efeitos sonoros (whoosh, pop, impacto, riser) |
| `hyperframes` (+ `-cli`, `-registry`) | projeto | Aberturas e títulos animados em HTML que viram vídeo |
| `remotion-video-creation` | projeto | Vídeos em código (React), se um dia quisermos telas de abertura mais elaboradas |
| `title-sequence-3d`, `motion-effects`, `ui-animation` | projeto | Títulos e efeitos de movimento dos cortes e da interface |
| `reel-export`, `short-video-distribution` | projeto | Conferir os cortes contra as regras de TikTok, Shorts e Reels (duração, área segura, formato) |
| `transcribe-captions`, `video-editing`, `get-video-duration` | sua conta | Transcrição e legendas, edição e conferência de duração em tarefas avulsas |

### Qualidade, testes e segurança

| Skill | Onde fica | Para que usamos aqui |
|---|---|---|
| `security-review` | Claude Code | Revisão de segurança antes de subir mudanças |
| `python-testing`, `fastapi-patterns`, `error-handling`, `api-design` | projeto | Testes do backend e do servidor FastAPI |
| `e2e-testing`, `webapp-testing` | projeto / sua conta | Testar a tela no navegador do começo ao fim (Playwright) |
| `windows-desktop-e2e` | sua conta | Testar no Windows, que é onde o sistema roda de verdade |
| `production-audit`, `verification-loop` | projeto / sua conta | Conferência completa antes de entregar |
| `systematic-debugging`, `investigate-first` | sua conta | Achar a causa de um erro antes de mexer no código |
| `safe-refactor`, `surgical-patch`, `ponytail` | sua conta / projeto | Mudanças pequenas e seguras, sem quebrar o que funciona |

### Interface (a tela do sistema)

| Skill | Onde fica | Para que usamos aqui |
|---|---|---|
| `accessibility`, `frontend-a11y` | projeto | Teclado, foco visível e contraste na tela do sistema |
| `web-design-guidelines`, `impeccable-design-polish`, `make-interfaces-feel-better` | projeto | Acabamento visual do tema Dark RGB |

### Instalação e economia de tokens

| Skill | Onde fica | Para que usamos aqui |
|---|---|---|
| `generating-python-installer` | sua conta | Se quiser, gerar um instalador de Windows com ícone, no lugar do `iniciar.bat` |
| `caveman`, `caveman-compress` | projeto | Respostas curtas e CLAUDE.md compacto (menos tokens) |
| `context-budget`, `token-budget-advisor` | sua conta | Medir e cortar o gasto de contexto em sessões longas |
| `graphify` + CodeGraph | sua conta / `.mcp.json` | Mapa do código (o Cérebro do sistema) |

### Tiradas do projeto em 29/11/2026

`react-patterns` e `react-performance` (eram do painel React do OpenShorts, que saiu), `newsletter-promo`
(promo de newsletter) e `model-showdown` (comparar modelos de IA): nada a ver com cortes de vídeo.

### Que não se aplicam a este sistema

Os plugins de vendas, CRM, finanças, jurídico, RH, Unity, Wix, Zoom, SEO e anúncios, e as skills de
outros trabalhos do dono, não servem para o Sistema de Cortes. Os plugins da Adobe e do Canva usam serviços externos (alguns pagos): só com pedido.

## Skills dentro do projeto

### `.claude/skills`

| Skill | O que faz |
|---|---|
| `accessibility` | Regras de acessibilidade: teclado, leitores de tela, contraste e foco visível |
| `animated-chart` | Gráfico animado feito em código, para mostrar números num vídeo |
| `api-design` | Boas práticas para desenhar a API do servidor (rotas, erros, respostas) |
| `apple-launch-film` | Vídeo de lançamento no estilo dos filmes de produto, feito em código |
| `brand-intake` | Entrevista curta que cria o guia visual (brand.md e MOTION.md) usado pelas skills de animação |
| `caveman` | Respostas curtas e diretas, sem enrolação, mantendo todo o conteúdo técnico (menos tokens) |
| `caveman-compress` | Reescreve um arquivo de texto (ex.: CLAUDE.md) de forma compacta para gastar menos contexto |
| `codebase-onboarding` | Mapeia um código desconhecido e gera um guia de arquitetura e um CLAUDE.md inicial |
| `cost-aware-llm-pipeline` | Corta custo de chamadas a modelos de IA: escolher modelo, cache e controle de gasto |
| `design-md` | Escreve o guia visual do projeto (design.md) |
| `design-system` | Extrai ou confere as cores, fontes e espaçamentos da interface |
| `e2e-testing` | Testes de ponta a ponta no navegador (Playwright) |
| `earshot` | Cria efeitos sonoros por código (whoosh, impacto, riser) e descreve o que um áudio tem |
| `error-handling` | Como tratar erros no código e mostrar mensagens claras |
| `fastapi-patterns` | Boas práticas do FastAPI, o servidor do sistema |
| `ffmpeg-skill` | Editar, conferir e exportar vídeo e áudio com o FFmpeg (cortes, legendas, volume, formatos) |
| `frontend-a11y` | Acessibilidade da tela: rótulos, foco, teclado e contraste |
| `hyperframes` | Animações em HTML que viram vídeo: aberturas, títulos e sobreposições |
| `hyperframes-cli` | Os comandos do HyperFrames: criar, conferir quadros, prévia e renderizar |
| `hyperframes-registry` | Blocos prontos do HyperFrames para montar animações mais rápido |
| `impeccable-design-polish` | Revisão de acabamento visual da interface |
| `launch-video` | Vídeo de lançamento curto feito em código |
| `loop-cover` | Capa animada em loop (para Reels e perfis) |
| `make-interfaces-feel-better` | Detalhes que deixam a interface mais agradável de usar |
| `milestone-reveal` | Animação para comemorar uma marca (ex.: seguidores) |
| `motion-brief-writer` | Escreve o roteiro de uma animação antes de produzir |
| `motion-effects` | Efeitos de movimento prontos para títulos e elementos |
| `motion-patterns` | Padrões de animação para a interface |
| `motion-prompt-writer` | Escreve pedidos detalhados para ferramentas de animação |
| `ponytail` | Mudanças pequenas e focadas no código, sem mexer no que não precisa |
| `ponytail-audit` | Auditoria de qualidade do código |
| `ponytail-debt` | Lista as dívidas técnicas do código |
| `ponytail-gain` | Mostra quanto a mudança melhorou o código |
| `ponytail-help` | Ajuda e comandos do ponytail |
| `ponytail-review` | Revisão de código focada no que importa |
| `production-audit` | Conferência completa antes de colocar em uso |
| `python-patterns` | Boas práticas de Python |
| `python-testing` | Como escrever e organizar os testes em Python (pytest) |
| `real-sound` | Monta trilhas e efeitos realistas a partir de gravações com licença |
| `reel-export` | Exporta a versão vertical para Reels e TikTok, com as regras de cada rede |
| `reference-to-motion` | Transforma um vídeo de referência em pedido de animação |
| `remotion-video-creation` | Vídeos feitos em código com o Remotion (React) |
| `search-first` | Pesquisar o que já existe antes de programar |
| `sfx-sync` | Coloca cada efeito sonoro no quadro exato da troca de imagem |
| `short-video-distribution` | Confere os cortes contra as regras de TikTok, Shorts e Reels (duração, área segura, formato) |
| `title-sequence-3d` | Abertura com títulos em 3D feita em código |
| `ui-animation` | Animações da interface: implementar, revisar e medir |
| `vox-explainer` | Vídeo explicativo no estilo de reportagem animada |
| `web-design-guidelines` | Regras de design web para revisar a tela |
