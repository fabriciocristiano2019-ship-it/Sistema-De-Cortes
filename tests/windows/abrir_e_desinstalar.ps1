# Abre pelo abrir.vbs (sem janela), usa a API como a tela usa, fecha pelo botão e desinstala.
$ErrorActionPreference = "Stop"
$pasta = $env:PROGRAMA
$api = "http://localhost:3010/api"
function No-Ar { try { Invoke-RestMethod "$api/estado" -TimeoutSec 3 | Out-Null; return $true } catch { return $false } }
function Esperar($segundos, $quer) {
    $fim = (Get-Date).AddSeconds($segundos)
    while ((Get-Date) -lt $fim) { if ((No-Ar) -eq $quer) { return }; Start-Sleep 1 }
    throw "Esperei $segundos s e o sistema continuou com no ar = $(-not $quer)"
}
Set-Location $pasta
wscript.exe "$pasta\abrir.vbs"
Esperar 90 $true
Write-Host "Abriu pelo atalho sem janela."

# envia o mesmo nome duas vezes: a segunda troca um arquivo que já existe, com o primeiro sendo lido pela prévia
$video = Join-Path $env:RUNNER_TEMP "curto.mp4"
$leitura = $null
foreach ($vez in 1, 2) {
    curl.exe -sS -f -T $video "$api/enviar?tipo=video&nome=curto.mp4"
    if ($LASTEXITCODE -ne 0) { throw "O envio $vez falhou" }
    if ($vez -eq 1) { $leitura = [IO.File]::Open("$pasta\input\video.mp4", "Open", "Read", "ReadWrite") }
}
$leitura.Close()
if (Get-ChildItem "$pasta\input" -Filter "*.parcial") { throw "Sobrou arquivo .parcial" }
Write-Host "Envio e troca de vídeo funcionaram."

Invoke-RestMethod "$api/desligar" -Method Post | Out-Null
Esperar 20 $false
Write-Host "Fechou pelo botão."

"S`r`nN`r`n`r`n`r`n" | cmd /c desinstalar.bat
Set-Location $env:RUNNER_TEMP
for ($k = 0; $k -lt 40 -and (Test-Path $pasta); $k++) { Start-Sleep 1 }
if (Test-Path $pasta) { Get-ChildItem $pasta -Recurse -File | Select-Object -First 10 FullName; throw "A pasta não foi apagada" }
if (Test-Path (Join-Path ([Environment]::GetFolderPath("Desktop")) "Sistema de Cortes.lnk")) { throw "Sobrou o atalho" }
if (Test-Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SistemaDeCortes") { throw "Sobrou o registro em Aplicativos" }
Write-Host "Desinstalou sem deixar rastros."
exit 0
