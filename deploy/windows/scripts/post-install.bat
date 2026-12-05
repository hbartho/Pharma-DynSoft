@echo off
REM Lance (ou met a jour) DynSoft Pharma apres l'installation : base, detection premiere installation (en base),
REM build des images, demarrage, attente de l'API, finalisation (parametres en base, .env reduit).
REM %1 = install | update (indicatif : le mode reel est determine par la base de donnees)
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

set PG_USER=dynpharma
set PG_DB=dynpharma
set PG_PASS=
set APP_PORT=
set CLOUD_IMPORT_ON_START=
set TENANT_SCHEMA=
for /f "usebackq tokens=1,* delims==" %%a in (".env") do (
  if /i "%%a"=="POSTGRES_USER" set PG_USER=%%b
  if /i "%%a"=="POSTGRES_DB" set PG_DB=%%b
  if /i "%%a"=="POSTGRES_PASSWORD" set PG_PASS=%%b
  if /i "%%a"=="APP_PORT" set APP_PORT=%%b
  if /i "%%a"=="CLOUD_IMPORT_ON_START" set CLOUD_IMPORT_ON_START=%%b
  if /i "%%a"=="TENANT_SCHEMA" set TENANT_SCHEMA=%%b
)
if "%APP_PORT%"=="" set APP_PORT=80

REM Secrets Docker hors .env : mot de passe PostgreSQL (celui saisi dans .env, deplace dans un fichier protege) et cle maitre de chiffrement
if not exist secrets mkdir secrets
if not exist secrets\db_password (
  if "!PG_PASS!"=="" for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "[guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N')"`) do set PG_PASS=%%i
  <nul set /p =!PG_PASS!> secrets\db_password
  echo secrets\db_password cree >> "%LOG%"
)
if not exist secrets\master_key (
  for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "[guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N')"`) do set MK=%%i
  <nul set /p =!MK!> secrets\master_key
  echo secrets\master_key cree >> "%LOG%"
)
icacls secrets /inheritance:r /grant:r "%USERNAME%":(OI)(CI)F /grant:r *S-1-5-18:(OI)(CI)F /grant:r *S-1-5-32-544:(OI)(CI)F >nul 2>&1
findstr /B /C:"POSTGRES_PASSWORD=" .env >nul 2>&1
if not errorlevel 1 (
  findstr /V /B /C:"POSTGRES_PASSWORD=" .env > .env.tmp
  move /y .env.tmp .env >nul
  echo POSTGRES_PASSWORD retire de .env >> "%LOG%"
)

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

REM Premiere installation = aucune installation enregistree dans la base
set INSTALLED=
for /f "usebackq delims=" %%i in (`docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -tAc "SELECT value FROM public.local_settings WHERE key='INSTALLED_AT'" 2^>nul`) do set INSTALLED=%%i
if "%INSTALLED%"=="" if not "%TENANT_SCHEMA%"=="" (
  REM installation anterieure (sans table local_settings) : la pharmacie est deja en base
  for /f "usebackq delims=" %%i in (`docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -tAc "SELECT 'legacy' FROM public.tenants WHERE database_name='%TENANT_SCHEMA%' LIMIT 1" 2^>nul`) do set INSTALLED=%%i
)
if not "%INSTALLED%"=="" (
  set MODE=update
) else (
  set MODE=install
  if not "%CLOUD_IMPORT_ON_START%"=="1" (
    echo ABANDON : CLOUD_IMPORT_ON_START different de 1 pour une premiere installation >> "%LOG%"
    echo Installation abandonnee : une premiere installation exige l'import des donnees depuis le cloud ^(CLOUD_IMPORT_ON_START=1 dans deploy\local\.env^). > "%STATUS%"
    exit /b 1
  )
)
echo Mode reel : %MODE% >> "%LOG%"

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
if /i "%MODE%"=="install" (
  docker compose stop backend frontend >nul 2>&1
  echo Installation abandonnee : la verification du jeton sur le cloud ou l'import des donnees a echoue ^(jeton invalide, CLOUD_SYNC_SLUG / TENANT_SCHEMA ne correspondant pas a la pharmacie, ou pas d'Internet^). Verifiez deploy\local\.env puis relancez l'installation. Detail dans "Journal du serveur". > "%STATUS%"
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

REM Parametres en base (chiffres) : .env reduit au port / schema / nom de base
findstr /B /C:"JWT_SECRET_KEY=" /C:"CLOUD_SYNC_TOKEN=" /C:"ORANGE_SMS_CLIENT_SECRET=" /C:"SUPERADMIN_PASSWORD=" /C:"SUPER_ADMIN_PHONE=" /C:"ORANGE_SMS_CLIENT_ID=" .env >nul 2>&1
if not errorlevel 1 (
  findstr /B /C:"POSTGRES_USER=" /C:"POSTGRES_DB=" /C:"APP_PORT=" /C:"UVICORN_WORKERS=" /C:"TENANT_SCHEMA=" /C:"GITHUB_REPO=" .env > .env.tmp
  move /y .env.tmp .env >nul
  echo .env reduit au port / schema / nom de base >> "%LOG%"
)

if /i "%MODE%"=="update" (
  echo Mise a jour terminee. Le serveur est pret : http://localhost:%APP_PORT% > "%STATUS%"
  exit /b 0
)
echo Installation terminee. Les donnees de la pharmacie ont ete importees depuis le cloud ; les parametres sensibles sont chiffres en base et le fichier .env ne contient plus aucun secret ^(mot de passe de la base et cle de chiffrement dans deploy\local\secrets, a sauvegarder^). Les employes se connectent avec leurs identifiants habituels : http://localhost:%APP_PORT% > "%STATUS%"
exit /b 0
