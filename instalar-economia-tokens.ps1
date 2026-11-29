# Instala no seu PC as 3 ferramentas de economia de token mais bem avaliadas do GitHub
# (contagem de estrelas em 29/11/2026). Rode no PowerShell, dentro da pasta do estúdio:
#
#   powershell -ExecutionPolicy Bypass -File .\instalar-economia-tokens.ps1
#
# 1. Caveman  (github.com/JuliusBrussee/caveman, ~123 mil estrelas, MIT/Apache-2.0)
#    O Claude responde curto, sem enrolação, mantendo todo o conteúdo técnico.
# 2. RTK      (github.com/rtk-ai/rtk, ~88 mil estrelas, Apache-2.0)
#    Encolhe a saída dos comandos (git, testes, listagens) antes de chegar ao Claude: 60-90% menos.
# 3. Headroom (github.com/headroomlabs-ai/headroom, ~81 mil estrelas, Apache-2.0)
#    Comprime arquivos, logs e respostas de ferramentas no caminho até o modelo.
#
# Tudo é grátis. Cada passo pergunta antes de mexer nas configurações globais do Claude Code.

$ErrorActionPreference = "Continue"

function Perguntar($texto) {
    $r = Read-Host "$texto (s/n)"
    return $r -match '^[sS]'
}

Write-Host "`n== 1/3 Caveman ==" -ForegroundColor Magenta
Write-Host "A skill do Caveman ja vem dentro do estudio (.claude/skills/caveman)."
Write-Host "Para usar em TODOS os projetos, ela pode virar plugin do Claude Code."
if (Get-Command claude -ErrorAction SilentlyContinue) {
    if (Perguntar "Instalar o plugin Caveman no Claude Code?") {
        claude plugin marketplace add JuliusBrussee/caveman
        claude plugin install caveman@caveman
    }
} else {
    Write-Host "Claude Code (comando 'claude') nao encontrado: fica so a skill deste projeto." -ForegroundColor Yellow
}

Write-Host "`n== 2/3 RTK ==" -ForegroundColor Cyan
if (-not (Get-Command rtk -ErrorAction SilentlyContinue)) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        winget install --id rtk-ai.rtk -e --accept-source-agreements --accept-package-agreements
        $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
    } else {
        Write-Host "Sem o winget. Baixe o rtk em github.com/rtk-ai/rtk/releases e rode este script de novo." -ForegroundColor Yellow
    }
}
if (Get-Command rtk -ErrorAction SilentlyContinue) {
    rtk gain | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "O 'rtk' instalado nao e o RTK certo (Rust Token Killer). Veja o INSTALL.md do rtk." -ForegroundColor Yellow
    } elseif (Perguntar "Ligar o RTK em todos os projetos do Claude Code (rtk init -g)? Ele faz backup do settings.json") {
        rtk init -g
    }
}

Write-Host "`n== 3/3 Headroom ==" -ForegroundColor Green
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command python -ErrorAction SilentlyContinue }
if ($py) {
    & $py.Source -m pip install --user "headroom-ai[proxy]==0.45.0"
    Write-Host "Pronto. Para abrir o Claude Code com o Headroom comprimindo o contexto:" -ForegroundColor Green
    Write-Host "    headroom wrap claude"
    Write-Host "Para desfazer: headroom unwrap claude"
} else {
    Write-Host "Python nao encontrado. Instale pelo python.org (marque Add to PATH) e rode de novo." -ForegroundColor Yellow
}

Write-Host "`nFeito. Veja quanto o RTK economizou com: rtk gain" -ForegroundColor Magenta
