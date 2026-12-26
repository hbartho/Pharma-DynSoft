@echo off
REM Active l'acces HTTPS sur le reseau local et prepare le dossier "certificat" a passer sur chaque poste.
REM   activer-https.bat                  active HTTPS (http reste accepte pendant l'equipement des postes)
REM   activer-https.bat obligatoire      renvoie les autres postes vers https
REM   activer-https.bat facultatif       accepte de nouveau http
REM   activer-https.bat apres-install    appele par l'installation : exporte et installe le certificat, sans pause
setlocal
cd /d "%~dp0"
set FORCER=
if /i "%~1"=="obligatoire" set FORCER=1
if /i "%~1"=="facultatif" set FORCER=0
set SILENCE=
if /i "%~1"=="apres-install" set SILENCE=1

if not defined SILENCE (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0preparer-https.ps1" -Forcer "%FORCER%"
  if errorlevel 1 (pause & exit /b 1)
  docker compose up -d backend frontend
  if errorlevel 1 (
    echo Echec du demarrage. Verifiez que Docker Desktop est lance et que le port HTTPS_PORT du fichier .env est libre.
    pause
    exit /b 1
  )
)
echo Attente du certificat...
set /a N=0
:attente
docker compose exec -T backend test -s /certs/serveur.crt >nul 2>&1 && goto pret
set /a N+=1
if %N% GEQ 30 (
  echo Certificat HTTPS non cree : le serveur reste accessible en http. Voir : docker compose logs backend
  if not defined SILENCE pause
  exit /b 1
)
timeout /t 2 /nobreak >nul
goto attente
:pret
if not exist certificat mkdir certificat
docker compose cp backend:/certs/ca.crt "certificat\DynPharma-certificat.crt" >nul 2>&1
if errorlevel 1 (
  echo Copie du certificat impossible.
  if not defined SILENCE pause
  exit /b 1
)
copy /y installer-certificat.bat certificat\ >nul
REM Sur ce PC : installe directement si cette fenetre est administrateur, sinon par le script dedie
certutil -addstore -f Root "certificat\DynPharma-certificat.crt" >nul 2>&1
if errorlevel 1 (
  if defined SILENCE (
    echo Certificat a installer sur ce PC : certificat\installer-certificat.bat
  ) else (
    call certificat\installer-certificat.bat
  )
)
echo.
echo HTTPS est pret. Adresses :
type certificat\adresses.txt
echo.
echo Sur chaque autre poste : copiez le dossier "certificat" ^(cle USB^), lancez installer-certificat.bat, puis ouvrez une de ces adresses.
if "%FORCER%"=="1" echo Les autres postes sont maintenant renvoyes vers https.
if not defined SILENCE pause
exit /b 0
