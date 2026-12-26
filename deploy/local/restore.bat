@echo off
REM Restaure une sauvegarde (.dump ou .dump.enc) dans la base locale. Glissez le fichier sur ce script ou : restore.bat backups\fichier.dump
REM Le fichier est verifie, la base actuelle est sauvegardee, puis tout est restaure en une fois : a la premiere erreur, rien ne change.
cd /d "%~dp0"
if "%~1"=="" (
  echo Usage : restore.bat backups\fichier.dump
  dir /b backups\*.dump backups\*.enc 2>nul
  pause
  exit /b 1
)
if not exist "%~1" (
  echo Fichier introuvable : %~1
  pause
  exit /b 1
)
if not exist backups mkdir backups
if /i not "%~dp1"=="%~dp0backups\" (
  copy /y "%~1" "backups\%~nx1" >nul
  if errorlevel 1 (
    echo Copie du fichier dans backups impossible : restauration non effectuee.
    pause
    exit /b 1
  )
)

echo ATTENTION : les donnees actuelles de la base locale seront remplacees par %~nx1
echo Elles seront d'abord sauvegardees dans backups.
set OK=
set /p OK=Continuer ? (oui/non) :
if /i not "%OK%"=="oui" exit /b 1

docker compose stop backend
if errorlevel 1 (
  echo Docker ne repond pas : lancez Docker Desktop. Restauration non effectuee.
  pause
  exit /b 1
)
docker compose run --rm --entrypoint python backend scripts/sauvegarde.py restaurer "/backups/%~nx1"
if errorlevel 1 (
  docker compose start backend
  echo.
  echo RESTAURATION NON EFFECTUEE ^(voir le message ci-dessus^). Les donnees precedentes sont toujours en place.
  pause
  exit /b 1
)
docker compose start backend
echo Restauration terminee.
pause
