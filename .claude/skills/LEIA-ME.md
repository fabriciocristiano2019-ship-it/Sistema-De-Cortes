# Skills do projeto (Claude Code)

Qualquer sessão do Claude Code aberta neste repositório (no PC ou no Codespaces) carrega estas skills sozinha.
Cópias fiéis dos originais, sem alteração no conteúdo. Cada pasta traz a licença original.

| Skill | Para que serve aqui | Origem (commit) | Licença |
|---|---|---|---|
| `ffmpeg-skill` | Editar, conferir e exportar vídeo/áudio com FFmpeg local: cortes, legendas, volume (-14 LUFS), formatos de Shorts/Reels/TikTok | kajisho5/ffmpeg-skill (f1c97cb) | MIT |
| `ponytail`, `ponytail-review`, `ponytail-audit`, `ponytail-debt`, `ponytail-gain`, `ponytail-help` | Mudanças pequenas e revisão de qualidade do código | DietrichGebert/ponytail (96608e0) | MIT |
| `hyperframes`, `hyperframes-cli`, `hyperframes-registry` | Animações em HTML que viram vídeo: aberturas, títulos, sobreposições para os cortes | heygen-com/hyperframes (06578d9) | Apache-2.0 |
| `fastapi-patterns`, `python-patterns`, `python-testing`, `api-design`, `error-handling` | Boas práticas do servidor (FastAPI/Python) e dos testes | affaan-m/ECC (3f14a10) | MIT |
| `frontend-a11y`, `accessibility`, `make-interfaces-feel-better`, `motion-patterns`, `design-system` | Tela do sistema: acessibilidade, acabamento visual | affaan-m/ECC (3f14a10) | MIT |
| `e2e-testing`, `production-audit`, `codebase-onboarding`, `search-first` | Testes no navegador, auditoria antes de publicar, guia do código, pesquisar antes de programar | affaan-m/ECC (3f14a10) | MIT |
| `impeccable-design-polish`, `web-design-guidelines`, `ui-animation`, `design-md` | Acabamento e revisão do painel (padrões da Vercel), animações de interface, guia visual do projeto | nexu-io/open-design (0725880) | Apache-2.0 |
| `short-video-distribution`, `remotion-video-creation`, `cost-aware-llm-pipeline` | Conferir cortes contra as regras de TikTok/Shorts/Reels, vídeos em React, custo do Gemini | affaan-m/ECC (3f14a10) | MIT |
| `brand-intake`, `motion-brief-writer`, `motion-prompt-writer`, `motion-effects`, `reference-to-motion`, `animated-chart`, `milestone-reveal`, `launch-video`, `vox-explainer`, `title-sequence-3d`, `apple-launch-film`, `loop-cover`, `reel-export` | Motion graphics feitos em código (HTML com `window.seek`, exportado para MP4/GIF): aberturas, gráficos animados, marcos de seguidores, vídeos de lançamento, versão vertical para Reels/TikTok | charlie947/motion-graphics-skills (229022e) | MIT |

## Regras de uso neste projeto

- **HyperFrames:** antes do primeiro uso, rode `npx hyperframes telemetry disable`. Não rode `events` nem `feedback` (enviam dados de uso). Recursos pagos da HeyGen (avatar, voz, `media-use`) não estão instalados e não devem ser contratados.
- **ffmpeg-skill:** pede FFmpeg 6.1 ou mais novo. O Codespaces (Debian bookworm) vem com 5.1: a maioria dos comandos funciona, mas alguns podem recusar.
- Nenhuma skill daqui pode receber chave de API colada no chat.
- **Motion graphics (charlie947):** comece pelo `brand-intake` só se quiser um padrão visual próprio; ele cria `brand.md`, `MOTION.md` e acrescenta um bloco ao `CLAUDE.md` (confira antes de commitar: o `CLAUDE.md` daqui tem a regra de só subir com ordem do dono). Algumas skills sugerem instalar outras (`emilkowalski/skills` apple-design): pergunte antes. Para exportar, use a `hyperframes` já instalada (telemetria desligada). `motion-prompt-writer` e `reference-to-motion` escrevem prompts para o Claude Motion; não constroem nada sozinhas. Os `.zip` da pasta `downloads` do repositório original vieram vazios e não foram copiados.

## Plugins oficiais da Anthropic (`.claude/settings.json`)

Ligados no projeto a partir de `anthropics/claude-plugins-official` (Apache-2.0, commit d7d3279):
`frontend-design` (painel React), `code-review` e `pr-review-toolkit` (revisão), `feature-dev` (funções novas
passo a passo), `code-simplifier` (limpeza de código) e `claude-md-management` (manter o CLAUDE.md em dia).

- No seu PC: abra o Claude Code nesta pasta, aceite a confiança da pasta e rode uma vez
  `claude plugin install <nome>@claude-plugins-official --scope project` para cada um.
- Sessões na nuvem (claude.ai/code) **não** carregam plugins do repositório; lá valem as skills desta pasta.
- Fora de propósito: `security-guidance` (instala um SDK a cada sessão e chama a API do Claude a cada resposta,
  custo escondido), os de LSP (pedem programas extras), `playwright` (o projeto já testa com Playwright direto)
  e os de outras linguagens ou serviços.

## Headroom (headroomlabs-ai/headroom, Apache-2.0): no seu Claude Code, não no sistema

Comprime o que a IA lê para gastar menos tokens. Não entra no código do sistema: ele comprime mensagens no
formato OpenAI/Anthropic, e o sistema fala com o Gemini pela biblioteca `google-genai`; e o que vai para a IA é
transcrição (texto corrido) e imagens, onde o próprio projeto mede economia pequena. Onde ajuda: nas suas
sessões longas do Claude Code no PC, com `uv tool install --python 3.13 "headroom-ai[all]"` e `headroom wrap claude`
(desfaz com `headroom unwrap claude`).

## Avaliados e não instalados

| Repositório | Motivo |
|---|---|
| browser-use/video-use | A transcrição depende só da ElevenLabs (paga) e a skill pede a chave colada no chat. O projeto já transcreve de graça com Whisper local. |
| OpenMontageInc/OpenMontage | Licença AGPL-3.0: copiar o código obrigaria o projeto inteiro a virar AGPL. |
| thedotmack/claude-mem | Plugin com serviço em segundo plano e banco de memória. No Codespaces o banco se perde quando o ambiente é apagado. Se quiser, instale no seu PC com `/plugin marketplace add thedotmack/claude-mem`. |
| modelscope/FunClip | Programa próprio (Gradio + reconhecimento de fala Paraformer, focado em chinês). Não é skill; o projeto já faz cortes por IA. |
| Anil-matcha/AI-Youtube-Shorts-Generator | A skill só comanda o programa dele, que faz o mesmo que o nosso. |
| affaan-m/ECC (outras 308) | Fora do assunto do projeto (outras linguagens, finanças, saúde, redes), já instaladas na sua conta (~80), ou: `social-publisher` (serviço pago SocialClaw), `repo-scan` e `security-scan` (baixam e executam código externo), `web-perimeter-owasp-2025-audit` (varre sites externos), `documentation-lookup` (exige conector Context7), `security-review` (mesmo nome da revisão embutida do Claude). |
| mutonby/openshorts | Mesma família do OpenShorts que serviu de base ao CORTES. A skill dele usa a API paga openshorts.app. Juntar o código novo dele de uma vez quebraria a versão Gaming. |
| nexu-io/open-design (outras 558) | É um aplicativo inteiro de design (com plano pago "Go/Cloud"), não um pacote de skills. Ficaram de fora: as de outros assuntos (slides, revistas, Figma, SwiftUI), as que usam serviços pagos (`fal-*`, `venice-*`, `imagegen-*`), `video-downloader` (baixar vídeo de terceiros) e `ui-ux-pro-max` (só um atalho vazio, sem o conteúdo). |

---

## Skills de áudio e economia de tokens (vieram do Estúdio)

Instaladas em 29-nov-2026 a partir do vídeo "Conserte o som do Claude" (três ferramentas grátis).
Todas com licença MIT; o arquivo LICENSE de cada uma está na própria pasta.

| Skill | Origem | Versão | Para que serve aqui |
|---|---|---|---|
| `earshot` | github.com/Leonxlnx/earshot (`skills/earshot`) | commit 7a7f7c5 | Fazer sons por código (whoosh, pop, impacto, riser, kits inteiros) e ouvir/descrever um áudio. O pacote Python vem em `requirements-audio.txt` e a VERONICA usa ele sozinha. |
| `real-sound` | github.com/Leonxlnx/earshot (`skills/real-sound`) | commit 7a7f7c5 | Montar um som que falta no catálogo a partir de gravações (receitas). |
| `sfx-sync` | github.com/Meraj-08/motion-studio-skills (`skills/sfx-sync`) | commit 132ad71 | A regra de posicionamento: o som cai no quadro em que o olho vê a mudança (o pico do whoosh no corte). |

A terceira ferramenta do vídeo, a API do Openverse, não é uma skill: está no código
(`backend/efeitos.py`) e liga com `TRILHA=openverse:<palavras>` no `.env`. Ela busca áudios
com licença aberta (CC0 e CC BY), baixa a trilha e grava os créditos num `.txt` ao lado do vídeo.

Não instalei a skill `sound-effects` do OpenMontage: ela usa a API paga da ElevenLabs.

## Economia de tokens (instalado em 29-nov-2026)

As 3 ferramentas mais bem avaliadas do GitHub para gastar menos tokens no Claude Code
(estrelas contadas em 29/11/2026). Todas grátis.

| Ferramenta | Origem | Licença | O que faz | Como fica neste projeto |
|---|---|---|---|---|
| Caveman | github.com/JuliusBrussee/caveman (~123 mil ★), commit e74a11c | MIT / Apache-2.0 | Respostas curtas, sem enrolação, com todo o conteúdo técnico. `/caveman` liga, "stop caveman" desliga. | Skills `caveman` e `caveman-compress` copiadas aqui |
| RTK (Rust Token Killer) | github.com/rtk-ai/rtk (~88 mil ★) | Apache-2.0 (motor de compressão BUSL-1.1, uso grátis) | Encolhe a saída de comandos (`git status`, testes, listas) antes de chegar ao Claude: 60-90% menos | Programa do PC: `instalar-economia-tokens.ps1` instala (winget) e liga (`rtk init -g`) |
| Headroom | github.com/headroomlabs-ai/headroom (~81 mil ★) | Apache-2.0 | Comprime arquivos, logs e respostas de ferramentas no caminho até o modelo | Programa do PC: o mesmo script instala (`pip`); abra o Claude com `headroom wrap claude` |

`caveman-compress` reescreve um arquivo de texto (ex.: CLAUDE.md) em "caveman" para economizar
contexto; ele manda o texto ao modelo configurado e guarda o original em outra pasta.


Em 29/11/2026 saíram `react-patterns`, `react-performance` (eram do painel React antigo), `newsletter-promo` e `model-showdown`. A lista das skills escolhidas para o sistema está em `docs/SKILLS.md`.
