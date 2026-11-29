# Desinstalador do Sistema de Cortes para Windows (chamado pelo desinstalar.bat).
# Apaga todos os rastros que o sistema deixou no computador:
#   * fecha o sistema, se ele estiver aberto;
#   * (se você quiser) guarda os seus vídeos em Vídeos\Sistema de Cortes antes de apagar;
#   * apaga os atalhos (Área de Trabalho e Menu Iniciar);
#   * tira o sistema de "Aplicativos instalados" do Windows;
#   * apaga o modelo de transcrição baixado (Whisper) e o cache do earshot;
#   * (se foi o instalador que instalou) oferece tirar o Python também;
#   * por último, apaga esta pasta inteira (programa, .venv, projetos, cache).

$ErrorActionPreference = "Continue"
$Pasta = Split-Path -Parent $MyInvocation.MyCommand.Path
$Nome = "Sistema de Cortes"
$Chave = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SistemaDeCortes"
$Registro = Join-Path $Pasta ".instalacao.json"

function Titulo($texto) { Write-Host ""; Write-Host "== $texto ==" -ForegroundColor Cyan }
function Perguntar($texto, $padrao = "S") {
    $r = Read-Host "$texto (S/N) [$padrao]"
    if ([string]::IsNullOrWhiteSpace($r)) { $r = $padrao }
    return $r -match "^[sS]"
}
function Apagar($caminho) {
    if ($caminho -and (Test-Path -LiteralPath $caminho)) {
        Remove-Item -LiteralPath $caminho -Recurse -Force -ErrorAction SilentlyContinue
        if (Test-Path -LiteralPath $caminho) { Write-Host "Não consegui apagar: $caminho" -ForegroundColor Yellow }
        else { Write-Host "Apagado: $caminho" }
    }
}

Clear-Host
Write-Host "Desinstalar o $Nome" -ForegroundColor Magenta
Write-Host "Pasta: $Pasta"
Write-Host "Isto apaga o programa e todos os rastros dele neste computador."
if (-not (Perguntar "Continuar?" "N")) { Write-Host "Nada foi apagado."; Read-Host "Pressione Enter para fechar"; exit 0 }

$feito = $null
if (Test-Path $Registro) { try { $feito = Get-Content $Registro -Raw -Encoding UTF8 | ConvertFrom-Json } catch { } }

# 1. Fechar o sistema -----------------------------------------------------------
Titulo "1/6 Fechando o sistema"
$pids = @()
try { $pids += (Get-NetTCPConnection -LocalPort 3010 -State Listen -ErrorAction SilentlyContinue).OwningProcess } catch { }
$pids += Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
    Where-Object { "$($_.CommandLine) $($_.ExecutablePath)" -like "*$Pasta*" } | ForEach-Object { $_.ProcessId }
foreach ($id in ($pids | Where-Object { $_ } | Sort-Object -Unique)) {
    taskkill /PID $id /T /F 2>$null | Out-Null
    Write-Host "Fechado o processo $id"
}
Start-Sleep -Seconds 1

# 2. Guardar os vídeos ----------------------------------------------------------
Titulo "2/6 Seus vídeos"
$prontos = Get-ChildItem (Join-Path $Pasta "output") -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -notlike ".*" }
$enviados = Get-ChildItem (Join-Path $Pasta "input") -File -Recurse -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -notlike ".*" -and $_.Name -ne "LEIA-ME.txt" -and $_.FullName -notlike "*\input\demo\*" }
if (($prontos.Count + $enviados.Count) -gt 0) {
    Write-Host "$($prontos.Count) vídeo(s) pronto(s) e $($enviados.Count) arquivo(s) enviado(s) por você."
    if (Perguntar "Guardar em Vídeos\$Nome antes de apagar?") {
        $destino = Join-Path ([Environment]::GetFolderPath("MyVideos")) $Nome
        New-Item -ItemType Directory -Force -Path (Join-Path $destino "prontos"), (Join-Path $destino "enviados") | Out-Null
        $prontos | ForEach-Object { Move-Item -LiteralPath $_.FullName -Destination (Join-Path $destino "prontos") -Force }
        $enviados | ForEach-Object { Move-Item -LiteralPath $_.FullName -Destination (Join-Path $destino "enviados") -Force }
        Write-Host "Guardados em: $destino" -ForegroundColor Green
    }
} else { Write-Host "Nenhum vídeo seu para guardar." }

# 3. Atalhos --------------------------------------------------------------------
Titulo "3/6 Atalhos"
$atalhos = @()
if ($feito -and $feito.atalhos) { $atalhos += $feito.atalhos }
$menu = Join-Path ([Environment]::GetFolderPath("Programs")) $Nome
$atalhos += Join-Path ([Environment]::GetFolderPath("Desktop")) "$Nome.lnk"
$atalhos += Join-Path ([Environment]::GetFolderPath("CommonDesktopDirectory")) "$Nome.lnk"
foreach ($a in ($atalhos | Sort-Object -Unique)) { Apagar $a }
Apagar $menu
if ($feito -and $feito.menu) { Apagar $feito.menu }

# 4. Aplicativos instalados -----------------------------------------------------
Titulo "4/6 Aplicativos instalados"
if (Test-Path $Chave) { Remove-Item -Path $Chave -Recurse -Force; Write-Host "Removido de Aplicativos instalados." }
else { Write-Host "Não estava registrado." }

# 5. Modelos e caches fora da pasta ---------------------------------------------
Titulo "5/6 Modelos e caches"
$hub = Join-Path $env:USERPROFILE ".cache\huggingface\hub"
$modelos = Get-ChildItem $hub -Directory -Filter "models--Systran--faster-whisper-*" -ErrorAction SilentlyContinue
foreach ($m in $modelos) { Apagar $m.FullName }
if (-not $modelos) { Write-Host "Nenhum modelo de transcrição baixado." }
foreach ($c in @((Join-Path $env:USERPROFILE ".cache\earshot"), (Join-Path $env:LOCALAPPDATA "earshot"))) { Apagar $c }
# pastas que ficaram vazias depois disso
foreach ($v in @($hub, (Join-Path $env:USERPROFILE ".cache\huggingface"))) {
    if ((Test-Path $v) -and -not (Get-ChildItem $v -Force -ErrorAction SilentlyContinue)) { Apagar $v }
}

# 6. Python (só se foi o instalador que instalou) -------------------------------
Titulo "6/6 Python"
if ($feito -and $feito.python_instalado_pelo_sistema) {
    Write-Host "O Python 3.12 foi instalado pelo instalador do $Nome."
    if (Perguntar "Remover o Python também? (diga N se outros programas usam Python)" "N") {
        winget uninstall -e --id Python.Python.3.12
    }
} else { Write-Host "O Python já estava no computador; fica como está." }

Write-Host ""
Write-Host "Observações:" -ForegroundColor Cyan
Write-Host "* As ferramentas de economia de tokens (Caveman, RTK, Headroom) são instaladas à parte."
Write-Host "  Se instalou e quiser tirar: 'claude plugin uninstall caveman@caveman', 'rtk init -g --uninstall'"
Write-Host "  e depois 'winget uninstall rtk-ai.rtk', e 'headroom unwrap claude' e 'py -m pip uninstall headroom-ai'."
Write-Host "* As preferências da tela (volume, luzes RGB) ficam no navegador, em localhost:3010."
Write-Host "  Para apagar: no navegador, limpe os dados do site localhost."

Write-Host ""
Write-Host "Por último, a pasta do sistema vai ser apagada: $Pasta" -ForegroundColor Yellow
Read-Host "Pressione Enter para terminar"
# Segurança: só apaga a pasta se ela for mesmo a do sistema.
if (-not ((Test-Path (Join-Path $Pasta "iniciar.py")) -and (Test-Path (Join-Path $Pasta "backend\server.py")))) {
    Write-Host "Esta pasta não parece ser a do $Nome; ela não foi apagada." -ForegroundColor Yellow
    exit 0
}
# A pasta inclui este próprio arquivo: um processo à parte espera este fechar e apaga tudo.
Set-Location $env:TEMP
$cmd = "/c timeout /t 3 /nobreak >nul & rmdir /s /q `"$Pasta`""
Start-Process -FilePath "cmd.exe" -ArgumentList $cmd -WindowStyle Hidden
Write-Host "Pronto. O $Nome foi desinstalado." -ForegroundColor Green
exit 0
