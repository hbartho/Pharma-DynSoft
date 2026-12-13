@echo off
REM Lance (ou met a jour) DynSoft Pharma apres l'installation : base, detection premiere installation (en base),
REM build des images, demarrage, attente de l'API, finalisation (parametres en base, .env reduit).
REM Installation uniquement (mode mise a jour en veille)
setlocal EnableDelayedExpansion
set MODE=%1
cd /d "%~dp0deploy\local"
set LOG=%~dp0install.log
set STATUS=%~dp0import-status.txt
if exist "%STATUS%" del "%STATUS%"
echo ==== %date% %time% post-install (%MODE%) ==== >> "%LOG%"

where docker >nul 2>&1 || (echo Docker introuvable >> "%LOG%" & exit /b 1)
docker info >nul 2>&1
if errorlevel 1 (
  echo Docker Desktop n'est pas lance : demarrage... >> "%LOG%"
  if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
  set /a N=0
  :waitdocker
  docker info >nul 2>&1 && goto dockerok
  set /a N+=1
  if %N% GEQ 36 (echo Docker Desktop ne repond pas >> "%LOG%" & echo Docker Desktop ne repond pas : lancez-le puis utilisez le raccourci "Demarrer le serveur". > "%STATUS%" & exit /b 1)
  timeout /t 5 /nobreak >nul
  goto waitdocker
)
:dockerok

call recover-secrets.bat >> "%LOG%" 2>&1
if errorlevel 1 (echo POSTGRES_PASSWORD manquant >> "%LOG%" & echo Mot de passe de la base ^(POSTGRES_PASSWORD^) manquant dans deploy\local\.env : renseignez-le puis relancez l'installation. > "%STATUS%" & exit /b 1)

set PG_USER=dynpharma
set PG_DB=dynpharma
set APP_PORT=
set CLOUD_IMPORT_ON_START=
set TENANT_SCHEMA=
for /f "usebackq tokens=1,* delims==" %%a in (".env") do (
  if /i "%%a"=="POSTGRES_USER" set PG_USER=%%b
  if /i "%%a"=="POSTGRES_DB" set PG_DB=%%b
  if /i "%%a"=="APP_PORT" set APP_PORT=%%b
  if /i "%%a"=="CLOUD_IMPORT_ON_START" set CLOUD_IMPORT_ON_START=%%b
  if /i "%%a"=="TENANT_SCHEMA" set TENANT_SCHEMA=%%b
)
if "%APP_PORT%"=="" set APP_PORT=80

if not exist backups mkdir backups
docker compose up -d db >> "%LOG%" 2>&1
set /a N=0
:waitdb
docker compose exec -T db pg_isready -U %PG_USER% -d %PG_DB% >nul 2>&1 && goto dbok
set /a N+=1
if %N% GEQ 30 (echo Base injoignable >> "%LOG%" & echo La base de donnees ne repond pas : consultez install.log. > "%STATUS%" & exit /b 1)
timeout /t 2 /nobreak >nul
goto waitdb
:dbok

REM Mot de passe PostgreSQL : aligne sur POSTGRES_PASSWORD du .env (evite "Base non prete" si la base existait deja)
docker compose exec -T db sh < sync-db-password.sh >> "%LOG%" 2>&1
if errorlevel 1 (echo Echec alignement mot de passe PostgreSQL >> "%LOG%" & echo Mot de passe de la base impossible a appliquer : POSTGRES_PASSWORD vide ou POSTGRES_USER / POSTGRES_DB differents de la base existante. > "%STATUS%" & exit /b 1)

REM Installation uniquement (mode mise a jour en veille) : CLOUD_IMPORT_ON_START=1 import du cloud, 0 pas d'import
set MODE=install
echo Mode : installation, CLOUD_IMPORT_ON_START=%CLOUD_IMPORT_ON_START% >> "%LOG%"

docker compose up -d --build >> "%LOG%" 2>&1
if errorlevel 1 (echo Echec docker compose up >> "%LOG%" & echo Echec du demarrage des conteneurs : consultez install.log. > "%STATUS%" & exit /b 1)

set /a N=0
:waitapi
curl -fsS http://localhost:%APP_PORT%/api/health >nul 2>&1 && goto apiok
set /a N+=1
if %N% GEQ 120 goto apifail
timeout /t 5 /nobreak >nul
goto waitapi
:apifail
echo API non joignable apres 10 min >> "%LOG%"
docker compose logs --no-color --tail 40 backend >> "%LOG%" 2>&1
if "%CLOUD_IMPORT_ON_START%"=="1" (
  docker compose stop backend frontend >nul 2>&1
  echo Installation abandonnee : l'import des donnees depuis le cloud a echoue ^(jeton invalide, pharmacie inconnue ou pas d'Internet^). Verifiez deploy\local\.env puis relancez l'installation. Detail dans "Journal du serveur". > "%STATUS%"
) else (
  echo Le serveur ne repond pas apres 10 min : consultez "Journal du serveur". > "%STATUS%"
)
exit /b 1
:apiok
echo Serveur pret sur http://localhost:%APP_PORT% >> "%LOG%"

set INSTALLED=
for /f "usebackq delims=" %%i in (`docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -tAc "SELECT value FROM public.local_settings WHERE key='INSTALLED_AT'" 2^>nul`) do set INSTALLED=%%i
if "%INSTALLED%"=="" (
  echo Installation non finalisee en base >> "%LOG%"
  echo Installation abandonnee : les parametres n'ont pas pu etre enregistres en base. Detail dans "Journal du serveur". > "%STATUS%"
  exit /b 1
)

REM Parametres en base : .env reduit aux acces PostgreSQL / port
findstr /B /C:"JWT_SECRET_KEY=" /C:"CLOUD_SYNC_TOKEN=" /C:"ORANGE_SMS_CLIENT_SECRET=" /C:"SUPERADMIN_PASSWORD=" .env >nul 2>&1
if not errorlevel 1 (
  findstr /B /C:"POSTGRES_USER=" /C:"POSTGRES_PASSWORD=" /C:"POSTGRES_DB=" /C:"APP_PORT=" /C:"UVICORN_WORKERS=" /C:"TENANT_SCHEMA=" /C:"GITHUB_REPO=" .env > .env.tmp
  move /y .env.tmp .env >nul
  echo .env reduit aux acces PostgreSQL >> "%LOG%"
)

if not "%CLOUD_IMPORT_ON_START%"=="1" (
  echo Installation terminee sans import depuis le cloud ^(CLOUD_IMPORT_ON_START=0^). Le serveur est pret : http://localhost:%APP_PORT% > "%STATUS%"
  exit /b 0
)
echo Installation terminee. Les donnees de la pharmacie ont ete importees depuis le cloud et les parametres sont enregistres en base ^(le fichier .env ne contient plus que les acces PostgreSQL^). Les employes se connectent avec leurs identifiants habituels : http://localhost:%APP_PORT% > "%STATUS%"
exit /b 0
