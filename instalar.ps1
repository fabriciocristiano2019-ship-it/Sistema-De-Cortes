# Instalador do Sistema de Cortes para Windows (chamado pelo instalar.bat).
# Instala só para o seu usuário: não precisa de administrador.
#
# O que ele faz, nesta ordem:
#   1. acha o Python do 3.10 ao 3.14 (se não tiver, oferece instalar pelo winget, só para o seu usuário);
#   2. cria o ambiente .venv dentro desta pasta e instala o que o sistema precisa;
#   3. (opcional) baixa já o modelo de transcrição, para o primeiro vídeo não esperar;
#   4. cria os atalhos na Área de Trabalho e no Menu Iniciar, com o ícone do sistema;
#   5. registra o sistema em "Aplicativos instalados" do Windows (com o desinstalador);
#   6. anota em .instalacao.json tudo o que criou fora desta pasta, para o desinstalar.bat
#      conseguir apagar cada rastro depois.

$ErrorActionPreference = "Stop"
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
function Falhar($texto) {
    Write-Host ""
    Write-Host $texto -ForegroundColor Red
    Read-Host "Pressione Enter para fechar"
    exit 1
}

# Devolve o comando do Python (programa e argumentos). O mais novo aceito é o 3.14: o 3.15 ainda não tem todas as peças do sistema.
function Achar-Python {
    $opcoes = @()
    foreach ($menor in 14, 13, 12, 11, 10) { $opcoes += , @("py", "-3.$menor") }
    $opcoes += , @("python")
    $opcoes += , @("python3")
    Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | ForEach-Object { $opcoes += , @($_.FullName) }
    foreach ($o in $opcoes) {
        if (-not (Get-Command $o[0] -ErrorAction SilentlyContinue)) { continue }
        $resto = @($o | Select-Object -Skip 1)
        try {
            $ok = & $o[0] @resto -c "import sys; print((3, 10) <= sys.version_info[:2] <= (3, 14) and sys.maxsize > 2**32)" 2>$null
            if ("$ok".Trim() -eq "True") { return $o }
        } catch { }
    }
    return $null
}
function Rodar-Python { & $py[0] @(@($py | Select-Object -Skip 1) + $args) }

Clear-Host
Write-Host "Instalador do $Nome" -ForegroundColor Magenta
Write-Host "Pasta: $Pasta"
Write-Host "Instala só para o seu usuário. Não precisa de administrador."

$feito = [ordered]@{ pasta = $Pasta; atalhos = @(); registro = $Chave; python_instalado_pelo_sistema = $false; data = (Get-Date).ToString("s") }
if (Test-Path $Registro) {
    try { $antigo = Get-Content $Registro -Raw -Encoding UTF8 | ConvertFrom-Json; $feito.python_instalado_pelo_sistema = [bool]$antigo.python_instalado_pelo_sistema } catch { }
}

# 1. Python ---------------------------------------------------------------------
Titulo "1/5 Python"
$py = @(Achar-Python | Where-Object { $_ })
if (-not $py) {
    Write-Host "Não encontrei um Python que sirva (do 3.10 ao 3.14, 64 bits)." -ForegroundColor Yellow
    if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Perguntar "Instalar o Python 3.12 agora pelo winget (só para o seu usuário)?")) {
        winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
        $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
        $py = @(Achar-Python | Where-Object { $_ })
        if ($py) { $feito.python_instalado_pelo_sistema = $true }
    }
    if (-not $py) {
        Start-Process "https://www.python.org/downloads/windows/"
        Falhar "Instale o Python 3.12 pelo site que abriu (marque 'Add python.exe to PATH') e rode o instalar.bat de novo."
    }
}
Write-Host "Python: $py" -ForegroundColor Green

# 2. Dependências ---------------------------------------------------------------
Titulo "2/5 Instalando o sistema (alguns minutos, só na primeira vez)"
Rodar-Python (Join-Path $Pasta "iniciar.py") --so-instalar
if ($LASTEXITCODE -ne 0) { Falhar "A instalação falhou. Veja a mensagem acima (internet ligada?)." }

# 3. Modelo de transcrição ------------------------------------------------------
Titulo "3/5 Modelo de transcrição"
if (Perguntar "Baixar agora o modelo de transcrição (cerca de 460 MB)? Senão, ele baixa no primeiro vídeo") {
    Rodar-Python (Join-Path $Pasta "iniciar.py") --baixar-modelo
    if ($LASTEXITCODE -ne 0) { Write-Host "Não deu para baixar agora; ele baixa no primeiro vídeo." -ForegroundColor Yellow }
}

# 4. Atalhos --------------------------------------------------------------------
Titulo "4/5 Atalhos"
$shell = New-Object -ComObject WScript.Shell
$icone = Join-Path $Pasta "web\icone.ico"
function Novo-Atalho($caminho, $alvo, $descricao, $argumentos = "") {
    $a = $shell.CreateShortcut($caminho)
    $a.TargetPath = $alvo
    $a.Arguments = $argumentos
    $a.WorkingDirectory = $Pasta
    $a.IconLocation = $icone
    $a.Description = $descricao
    $a.Save()
    $script:feito.atalhos += $caminho
    Write-Host "Atalho: $caminho"
}
$menu = Join-Path ([Environment]::GetFolderPath("Programs")) $Nome
New-Item -ItemType Directory -Force -Path $menu | Out-Null
$feito.menu = $menu
Novo-Atalho (Join-Path ([Environment]::GetFolderPath("Desktop")) "$Nome.lnk") (Join-Path $env:WINDIR "System32\wscript.exe") "Abrir o $Nome" "`"$(Join-Path $Pasta 'abrir.vbs')`""
Novo-Atalho (Join-Path $menu "$Nome.lnk") (Join-Path $env:WINDIR "System32\wscript.exe") "Abrir o $Nome" "`"$(Join-Path $Pasta 'abrir.vbs')`""
Novo-Atalho (Join-Path $menu "Desinstalar $Nome.lnk") (Join-Path $Pasta "desinstalar.bat") "Apagar o $Nome deste computador"

# 5. Aplicativos instalados -----------------------------------------------------
Titulo "5/5 Registrando em Aplicativos instalados"
New-Item -Path $Chave -Force | Out-Null
$valores = @{
    DisplayName = $Nome; DisplayVersion = "1.0"; Publisher = "Sistema de Cortes"; DisplayIcon = $icone
    InstallLocation = $Pasta; UninstallString = "`"$(Join-Path $Pasta 'desinstalar.bat')`""
    QuietUninstallString = "`"$(Join-Path $Pasta 'desinstalar.bat')`""
}
foreach ($k in $valores.Keys) { New-ItemProperty -Path $Chave -Name $k -Value $valores[$k] -PropertyType String -Force | Out-Null }
New-ItemProperty -Path $Chave -Name NoModify -Value 1 -PropertyType DWord -Force | Out-Null
New-ItemProperty -Path $Chave -Name NoRepair -Value 1 -PropertyType DWord -Force | Out-Null

$feito | ConvertTo-Json -Depth 4 | Set-Content -Path $Registro -Encoding UTF8

Write-Host ""
Write-Host "Pronto! O $Nome está instalado." -ForegroundColor Green
Write-Host "Para abrir: atalho na Área de Trabalho ou no Menu Iniciar (abre sem janela preta)."
Write-Host "Para fechar: botão Fechar o programa, no canto de cima da tela."
Write-Host "Para desinstalar: 'Desinstalar $Nome' no Menu Iniciar, ou em Configurações > Aplicativos."
if (Perguntar "Abrir o sistema agora?") {
    Start-Process -FilePath (Join-Path $env:WINDIR "System32\wscript.exe") -ArgumentList "`"$(Join-Path $Pasta 'abrir.vbs')`"" -WorkingDirectory $Pasta
}
