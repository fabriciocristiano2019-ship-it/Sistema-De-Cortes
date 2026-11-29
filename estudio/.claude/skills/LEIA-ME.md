# Skills de áudio do Estúdio IA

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
