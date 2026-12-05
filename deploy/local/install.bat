@echo off
REM Installation / mise a jour de DynSoft Pharma en local (Windows - Docker Desktop)
REM Premiere installation : .env complet -> import cloud obligatoire -> parametres enregistres en base -> .env reduit aux acces PostgreSQL.
setlocal EnableDelayedExpansion
cd /d "%~dp0"

where docker >nul 2>&1
if errorlevel 1 (
  echo Docker Desktop n'est pas installe. Telechargez-le : https://www.docker.com/products/docker-desktop/
  pause
  exit /b 1
)

if not exist .env (
  copy /y env.example.txt .env >nul
  echo Fichier de configuration .env cree dans %CD%
  echo ^>^>^> Ouvrez-le avec le Bloc-notes, remplacez toutes les valeurs CHANGEZ_MOI ^(et renseignez TENANT_SCHEMA, CLOUD_SYNC_*^), puis relancez install.bat
  echo.
  echo Ouverture du Bloc-notes...
  start notepad .env
  pause
  exit /b 0
)

findstr /C:"CHANGEZ_MOI" .env >nul
if not errorlevel 1 (
  echo Le fichier .env contient encore des valeurs CHANGEZ_MOI. Modifiez-les avant de continuer.
  pause
  exit /b 1
)

set PG_USER=dynpharma
set PG_DB=dynpharma
set PG_PASS=
set CLOUD_IMPORT_ON_START=
set TENANT_SCHEMA=
set CLOUD_SYNC_URL=
set CLOUD_SYNC_SLUG=
set CLOUD_SYNC_TOKEN=
set APP_PORT=
for /f "usebackq tokens=1,* delims==" %%a in (".env") do (
  if /i "%%a"=="POSTGRES_USER" set PG_USER=%%b
  if /i "%%a"=="POSTGRES_DB" set PG_DB=%%b
  if /i "%%a"=="POSTGRES_PASSWORD" set PG_PASS=%%b
  if /i "%%a"=="CLOUD_IMPORT_ON_START" set CLOUD_IMPORT_ON_START=%%b
  if /i "%%a"=="TENANT_SCHEMA" set TENANT_SCHEMA=%%b
  if /i "%%a"=="CLOUD_SYNC_URL" set CLOUD_SYNC_URL=%%b
  if /i "%%a"=="CLOUD_SYNC_SLUG" set CLOUD_SYNC_SLUG=%%b
  if /i "%%a"=="CLOUD_SYNC_TOKEN" set CLOUD_SYNC_TOKEN=%%b
  if /i "%%a"=="APP_PORT" set APP_PORT=%%b
)
if "%APP_PORT%"=="" set APP_PORT=80

REM Secrets Docker hors .env : mot de passe PostgreSQL (celui saisi dans .env, deplace dans un fichier protege) et cle maitre de chiffrement
if not exist secrets mkdir secrets
if not exist secrets\db_password (
  if "!PG_PASS!"=="" for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "[guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N')"`) do set PG_PASS=%%i
  <nul set /p =!PG_PASS!> secrets\db_password
  echo Mot de passe PostgreSQL enregistre dans secrets\db_password.
)
if not exist secrets\master_key (
  for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "[guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N')"`) do set MK=%%i
  <nul set /p =!MK!> secrets\master_key
  echo Cle de chiffrement generee dans secrets\master_key ^(ne la perdez pas : sans elle, reinstallation depuis le cloud^).
)
icacls secrets /inheritance:r /grant:r "%USERNAME%":(OI)(CI)F /grant:r *S-1-5-18:(OI)(CI)F /grant:r *S-1-5-32-544:(OI)(CI)F >nul 2>&1
findstr /B /C:"POSTGRES_PASSWORD=" .env >nul 2>&1
if not errorlevel 1 (
  findstr /V /B /C:"POSTGRES_PASSWORD=" .env > .env.tmp
  move /y .env.tmp .env >nul
  echo POSTGRES_PASSWORD retire de .env ^(desormais dans secrets\db_password^).
)

if not exist backups mkdir backups
echo Demarrage de la base de donnees...
docker compose up -d db
if errorlevel 1 (
  echo Echec du demarrage. Verifiez que Docker Desktop est lance.
  pause
  exit /b 1
)
set /a N=0
:waitdb
docker compose exec -T db pg_isready -U %PG_USER% -d %PG_DB% >nul 2>&1 && goto dbok
set /a N+=1
if %N% GEQ 30 (
  echo La base de donnees ne repond pas ^(fichier secrets\db_password modifie apres une premiere installation ?^).
  pause
  exit /b 1
)
timeout /t 2 /nobreak >nul
goto waitdb
:dbok

REM Premiere installation = aucune installation enregistree dans la base (et non : presence d'un dossier)
set INSTALLED=
for /f "usebackq delims=" %%i in (`docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -tAc "SELECT value FROM public.local_settings WHERE key='INSTALLED_AT'" 2^>nul`) do set INSTALLED=%%i
if "%INSTALLED%"=="" if not "%TENANT_SCHEMA%"=="" (
  REM installation anterieure (sans table local_settings) : la pharmacie est deja en base
  for /f "usebackq delims=" %%i in (`docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -tAc "SELECT 'legacy' FROM public.tenants WHERE database_name='%TENANT_SCHEMA%' LIMIT 1" 2^>nul`) do set INSTALLED=%%i
)
if not "%INSTALLED%"=="" (
  set MODE=update
  echo Installation existante detectee ^(base de donnees joignable^) : MISE A JOUR.
) else (
  set MODE=install
  echo Aucune installation dans la base : PREMIERE INSTALLATION.
  if not "%CLOUD_IMPORT_ON_START%"=="1" (
    echo ABANDON : CLOUD_IMPORT_ON_START doit valoir 1 pour une premiere installation ^(import des donnees depuis le cloud^).
    pause
    exit /b 1
  )
  if "%TENANT_SCHEMA%"=="" (echo ABANDON : TENANT_SCHEMA manquant dans .env. & pause & exit /b 1)
  if "%CLOUD_SYNC_URL%"=="" (echo ABANDON : CLOUD_SYNC_URL manquant dans .env. & pause & exit /b 1)
  if "%CLOUD_SYNC_SLUG%"=="" (echo ABANDON : CLOUD_SYNC_SLUG manquant dans .env. & pause & exit /b 1)
  if "%CLOUD_SYNC_TOKEN%"=="" (echo ABANDON : CLOUD_SYNC_TOKEN manquant dans .env. & pause & exit /b 1)
)

echo Construction des images et demarrage (premiere fois : 5 a 15 minutes)...
docker compose up -d --build
if errorlevel 1 (
  echo Echec du demarrage. Verifiez que Docker Desktop est lance.
  pause
  exit /b 1
)

echo.
echo Attente du demarrage du backend...
set /a N=0
:waitapi
curl -fsS http://localhost:%APP_PORT%/api/health >nul 2>&1 && goto apiok
set /a N+=1
if %N% GEQ 60 goto apiok
timeout /t 5 /nobreak >nul
goto waitapi
:apiok

set INSTALLED=
for /f "usebackq delims=" %%i in (`docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -tAc "SELECT value FROM public.local_settings WHERE key='INSTALLED_AT'" 2^>nul`) do set INSTALLED=%%i
if "%INSTALLED%"=="" (
  echo.
  echo ECHEC : l'installation n'a pas pu etre finalisee ^(import cloud impossible : jeton, pharmacie ou connexion Internet^).
  echo Dernieres lignes du journal backend :
  docker compose logs --no-color --tail 30 backend
  docker compose stop backend frontend >nul 2>&1
  echo Corrigez deploy\local\.env puis relancez install.bat
  pause
  exit /b 1
)

REM Les parametres sont en base (chiffres) : on ne garde dans .env que ce dont Docker a besoin pour demarrer
findstr /B /C:"JWT_SECRET_KEY=" /C:"CLOUD_SYNC_TOKEN=" /C:"ORANGE_SMS_CLIENT_SECRET=" /C:"SUPERADMIN_PASSWORD=" /C:"SUPER_ADMIN_PHONE=" /C:"ORANGE_SMS_CLIENT_ID=" .env >nul 2>&1
if not errorlevel 1 (
  findstr /B /C:"POSTGRES_USER=" /C:"POSTGRES_DB=" /C:"APP_PORT=" /C:"UVICORN_WORKERS=" /C:"TENANT_SCHEMA=" /C:"GITHUB_REPO=" .env > .env.tmp
  move /y .env.tmp .env >nul
  echo Parametres sensibles enregistres en base ^(chiffres^) et retires de .env ^(il ne contient plus que le port, le schema et le nom de la base^).
)

echo.
echo DynSoft Pharma est demarre (%MODE%).
echo   Sur ce PC : http://localhost:%APP_PORT%
echo   Depuis un autre poste du reseau : http://ADRESSE_IP_DE_CE_PC:%APP_PORT%   (voir ipconfig)
echo.
echo Journal backend : docker compose logs -f backend
pause
