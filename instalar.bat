@echo off
rem Sistema de Cortes - instalador (duplo clique). Roda o instalar.ps1 desta pasta.
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
pause
