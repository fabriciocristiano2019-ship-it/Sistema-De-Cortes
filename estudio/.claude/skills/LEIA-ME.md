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
