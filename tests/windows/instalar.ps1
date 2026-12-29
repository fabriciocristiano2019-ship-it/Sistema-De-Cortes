# Roda o instalar.bat respondendo "não" ao download do modelo e a abrir o sistema.
$ErrorActionPreference = "Stop"
Set-Location $env:PROGRAMA
"N`r`nN`r`n`r`n`r`n" | cmd /c instalar.bat
if ($LASTEXITCODE -ne 0) { throw "O instalar.bat terminou com erro $LASTEXITCODE" }
foreach ($arq in @(".venv\Scripts\python.exe", ".venv\.instalado", ".instalacao.json")) {
    if (-not (Test-Path $arq)) { throw "Faltou $arq depois de instalar" }
}
$atalho = Join-Path ([Environment]::GetFolderPath("Desktop")) "Sistema de Cortes.lnk"
if (-not (Test-Path $atalho)) { throw "Faltou o atalho da Área de Trabalho" }
if (-not (Test-Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SistemaDeCortes")) { throw "Faltou o registro em Aplicativos" }
Write-Host "Instalação conferida."
exit 0
