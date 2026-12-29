@echo off
rem Sistema de Cortes - duplo clique para abrir. Precisa do Python 3.10 a 3.14 (python.org, marque "Add to PATH").
cd /d "%~dp0"
where py >nul 2>nul && py -3 -c "" >nul 2>nul
if errorlevel 1 (python iniciar.py %*) else (py -3 iniciar.py %*)
rem aberto pelo abrir.vbs (sem janela): nunca para esperando uma tecla que ninguém vê
if errorlevel 1 if not defined SC_OCULTO pause
