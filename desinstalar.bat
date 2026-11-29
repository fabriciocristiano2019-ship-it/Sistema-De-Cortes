@echo off
rem Sistema de Cortes - desinstalador (duplo clique). Roda o desinstalar.ps1 desta pasta.
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0desinstalar.ps1"

