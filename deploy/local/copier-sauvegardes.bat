@echo off
REM Choisit le second support des sauvegardes (cle USB, autre disque) et programme la copie quotidienne.
setlocal
cd /d "%~dp0"
echo Les sauvegardes chiffrees seront copiees chaque jour sur un second support.
echo Exemple : E:\Sauvegardes DynPharma
set DEST=
set /p DEST=Dossier de destination : 
if not defined DEST exit /b 1
set DEST=%DEST:"=%
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0copier-sauvegardes.ps1" -Configurer "%DEST%\."
pause
