@echo off
REM A lancer une fois sur chaque poste (caisse, bureau) : le navigateur reconnait alors le serveur DynPharma du commerce.
REM Le certificat ne vaut que pour ce serveur et les adresses du reseau local.
cd /d "%~dp0"
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b 0
)
REM Lance depuis deploy\local sur le PC serveur : le certificat est dans le dossier "certificat"
if not exist DynPharma-certificat.crt if exist certificat\DynPharma-certificat.crt cd certificat
if not exist DynPharma-certificat.crt (
  echo Certificat introuvable.
  echo Sur le PC serveur : lancez d'abord activer-https.bat. Sur un autre poste : copiez tout le dossier "certificat", puis lancez ce script depuis ce dossier.
  pause
  exit /b 1
)
certutil -addstore -f Root DynPharma-certificat.crt
if errorlevel 1 (
  echo Echec de l'installation du certificat.
  pause
  exit /b 1
)
echo.
echo Certificat installe. Fermez puis rouvrez le navigateur, et ouvrez une de ces adresses :
if exist adresses.txt type adresses.txt
pause
