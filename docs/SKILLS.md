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

### `.claude/skills` (49)

| Skill | O que faz |
|---|---|
| `accessibility` | Design, implement, and audit accessible UI to WCAG 2.2 Level AA across Web, iOS, and Android — semantic ARIA roles and labels, accessibility traits and hints, focus… |
| `animated-chart` | Make a looping animated chart for LinkedIn or a newsletter in code with Claude Code. Bars that become a line, a number that counts up, a before and after. Every value… |
| `api-design` | REST API design patterns including resource naming, status codes, pagination, filtering, error responses, versioning, and rate limiting for production APIs. Use when… |
| `apple-launch-film` | Rebuild an Apple-style Mac launch film entirely in code with Claude Code. A thin menu bar, the black notch growing into widgets one scene at a time, full-screen gradient… |
| `brand-intake` | The setup step every other skill in this pack reads. A short interview plus 3 to 5 reference frames becomes two files in your project, brand.md (who you are, what you… |
| `caveman` | Terse caveman voice: answer first, fluff gone, every technical fact kept. Use for /caveman, "caveman mode", "talk like caveman", "be brief", "less tokens". Stays on… |
| `caveman-compress` | Compress a memory file such as CLAUDE.md or a todo list into caveman format to save input tokens, keeping a readable backup. Sends the file's text to the configured… |
| `codebase-onboarding` | Analyze an unfamiliar codebase and generate a structured onboarding guide with architecture map, key entry points, conventions, and a starter CLAUDE.md. Use when joining… |
| `cost-aware-llm-pipeline` | Cost optimization patterns for LLM API usage — model routing by task complexity, budget tracking, retry logic, and prompt caching. Use when LLM spend needs to come down,… |
| `design-md` | Create and manage DESIGN.md files. Useful for capturing design direction, tokens, and visual rules in a single source of truth. |
| `design-system` | Generate a design system from an existing codebase or audit one for visual consistency: extract tokens (colors, typography, spacing, shadows) into design-tokens.json and… |
| `e2e-testing` | Playwright E2E testing patterns, Page Object Model, configuration, CI/CD integration, artifact management, and flaky test strategies. Use when writing Playwright tests,… |
| `earshot` | Make sounds with earshot whenever a product, game, page, animation or film needs a sound and no recording is at hand - interface sounds (taps, toggles, hovers, typing,… |
| `error-handling` | Patterns for robust error handling across TypeScript, Python, and Go. Covers typed errors, error boundaries, retries, circuit breakers, and user-facing error messages.… |
| `fastapi-patterns` | FastAPI best practices covering project structure, Pydantic v2 schemas, dependency injection, async handlers, authentication, authorization, transactional service… |
| `ffmpeg-skill` | Edit video and audio with local FFmpeg: cut, join, reframe, speed, captions, overlays, silence removal, sync, loudness, HDR to SDR, platform exports and checks. Use… |
| `frontend-a11y` | Accessibility patterns for React and Next.js — semantic HTML, ARIA attributes, form labeling, keyboard navigation, focus management, and screen reader support. Use when… |
| `hyperframes` | Read first to make, edit, animate or render any video with HyperFrames (HTML rendered to video), including launch films, explainers, music videos, charts, maps, vertical… |
| `hyperframes-cli` | HyperFrames CLI - scaffold, check frames, edit timelines, preview, render, share and project history; read JSON and recover from failures. |
| `hyperframes-registry` | About 450 ready-made HyperFrames blocks and components installed as editable source - transitions, overlays, titles, kinetic type, captions, charts, map overlays, 3D,… |
| `impeccable-design-polish` | Follow-up design polish skill inspired by Impeccable. Use after a web or HTML artifact exists to audit, critique, polish, animate, harden, and prepare the page for a… |
| `launch-video` | Make a 30-45 second product launch video in code with Claude Code, the kind SaaS companies post on launch day. One sentence split across scenes, real product screens… |
| `loop-cover` | Turn a newsletter or blog cover into a seamless looping GIF at 896 x 640, 180 frames at 20fps. Only the one element you name moves, the loop is rotated so frame 1 shows… |
| `make-interfaces-feel-better` | Apply concrete design-engineering details that make interfaces feel polished. Use when reviewing or improving UI spacing, typography, borders, shadows, motion, hit… |
| `milestone-reveal` | Make a 12-second looping milestone clip in code with Claude Code. Thousands of tiny points drift like a night sky, pull together into your real number (followers,… |
| `motion-brief-writer` | Turns a rough idea for an animated graphic into a precise build brief for Claude Code, in your own brand. Asks for anything essential first (exact numbers, size, length,… |
| `motion-effects` | Build any of 16 premium motion effects from scratch in your own brand, as one 8-second looping HTML file with window.seek(seconds) so it exports frame-exact to MP4 or… |
| `motion-patterns` | Production-ready animation patterns for React / Next.js — button, modal, toast, stagger, page transitions, exit animations, scroll, and layout — built on… |
| `motion-prompt-writer` | Write a complete 8-part Claude Motion prompt (The bar, Format, The one rule, Look, Motion, Never, Before you finish, The scene) for one short looping motion graphic, in… |
| `ponytail` | Lazy senior dev mode: the smallest change that fully solves the task, and a reply a busy human understands in one read. Use on any coding task (writing, fixing,… |
| `ponytail-audit` | Quality audit of a whole repo: bugs, security holes, what breaks under real load, risky code without tests, slow paths, and what to delete, merge or split. Ranked, each… |
| `ponytail-debt` | List every `shortcut:` comment (and older `ponytail:` ones) as a debt ledger. One-shot report, changes nothing. Use for "ponytail debt", "what did ponytail defer", "list… |
| `ponytail-gain` | Show ponytail's measured savings (code, cost, speed) from the benchmark. One-shot display. Use for /ponytail-gain, "what does ponytail save", "ponytail impact". |
| `ponytail-help` | Quick reference for ponytail levels, skills and commands. One-shot display. Use for /ponytail-help, "ponytail help", "how do I use ponytail". |
| `ponytail-review` | Quality review of a change: is the logic right, is it safe, does it hold under real load, is risky code tested, is it fast enough, and is every line needed. Reads the… |
| `production-audit` | Local-evidence production readiness audit for shipped apps, pre-launch reviews, post-merge checks, and "what breaks in prod?" questions without sending repo data to an… |
| `python-patterns` | Pythonic idioms, PEP 8 standards, type hints, and best practices for building robust, efficient, and maintainable Python applications. Use when writing or reviewing… |
| `python-testing` | Python testing strategies using pytest, TDD methodology, fixtures, mocking, parametrization, and coverage requirements. Use when writing pytest tests — fixtures, mocks,… |
| `real-sound` | Build premium, realistic soundtracks for code-made videos and animations from real licensed recordings - launch films, product and feature videos, UI walkthroughs, logo… |
| `reel-export` | Turn any horizontal or square motion video into a 1080 x 1920 Instagram Reel or TikTok that uploads cleanly. Headline and logos inside the safe zone, H.264, yuv420p,… |
| `reference-to-motion` | Turn references you admire into a scene-by-scene Claude Motion prompt for your own topic and brand. Takes a video for the moves (screenshots, frames or a contact sheet… |
| `remotion-video-creation` | Best practices for Remotion - Video creation in React. 29 domain-specific rules covering 3D, animations, audio, captions, charts, transitions, and more. Use when… |
| `search-first` | Research-before-coding workflow: search npm/PyPI, MCP servers, skills, and GitHub for existing tools before writing custom code, then adopt, extend, or build. Launches… |
| `sfx-sync` | Design, synthesize and place sound effects so each one lands on the frame the eye sees and is heard on laptop and phone speakers: UI clicks, typing, taps, sends,… |
| `short-video-distribution` | Ship a finished vertical video to TikTok, YouTube Shorts, and Instagram Reels. Checks the file against each platform's limits, writes native captions and titles, handles… |
| `title-sequence-3d` | Make a cinematic 3D title sequence (8-15 seconds) in code with Claude Code and Three.js. A camera moves through a lit scene, such as a rainy street at night with brand… |
| `ui-animation` | Implement, review, and measure UI motion. Reconstruct easing, springs and gestures from a recording using bundled frame extraction, tracking and curve-fitting tools when… |
| `vox-explainer` | Make a short Vox-style documentary explainer (30-60 seconds) entirely in code with Claude Code. Torn paper, halftone texture, bold condensed type, motion on twos. Use… |
| `web-design-guidelines` | Review UI code for Web Interface Guidelines compliance by the Vercel engineering team. Covers layout, typography, color, motion, and accessibility for product UI. |
