@echo off
REM Lance (ou met a jour) DynPharma apres l'installation - sans fichier .env de configuration.
REM Secrets generes dans deploy\local\secrets ; pharmacie / jeton cloud saisis dans l'assistant web au premier demarrage.
REM %1 = port HTTP choisi dans l'installateur (80 par defaut)
setlocal EnableDelayedExpansion
set APP_PORT=%1
if "%APP_PORT%"=="" set APP_PORT=80
cd /d "%~dp0deploy\local"
set LOG=%~dp0install.log
set STATUS=%~dp0import-status.txt
if exist "%STATUS%" del "%STATUS%"
echo ==== %date% %time% post-install (port %APP_PORT%) ==== >> "%LOG%"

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

REM Ancienne installation configuree par .env : valeurs non sensibles conservees, pharmacie memorisee en base, secrets deplaces
set PG_USER=dynpharma
set PG_DB=dynpharma
set LEGACY_SCHEMA=
set LEGACY_WORKERS=2
if exist .env (
  for /f "usebackq tokens=1,* delims==" %%a in (".env") do (
    if /i "%%a"=="POSTGRES_USER" if not "%%b"=="" set PG_USER=%%b
    if /i "%%a"=="POSTGRES_DB" if not "%%b"=="" set PG_DB=%%b
    if /i "%%a"=="APP_PORT" if not "%%b"=="" set APP_PORT=%%b
    if /i "%%a"=="TENANT_SCHEMA" set LEGACY_SCHEMA=%%b
    if /i "%%a"=="UVICORN_WORKERS" if not "%%b"=="" set LEGACY_WORKERS=%%b
    if /i "%%a"=="POSTGRES_PASSWORD" if not "%%b"=="" (
      if not exist secrets mkdir secrets
      <nul set /p =%%b> secrets\db_password
    )
  )
)

if not exist secrets mkdir secrets
if not exist backups mkdir backups
if not exist secrets\db_password (
  for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "[guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N')"`) do set PW=%%i
  <nul set /p =!PW!> secrets\db_password
  echo secrets\db_password cree >> "%LOG%"
)
if not exist secrets\master_key (
  for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "[guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N')"`) do set MK=%%i
  <nul set /p =!MK!> secrets\master_key
  echo secrets\master_key cree >> "%LOG%"
)
icacls secrets /inheritance:r /grant:r "%USERNAME%":(OI)(CI)F /grant:r *S-1-5-18:(OI)(CI)F /grant:r *S-1-5-32-544:(OI)(CI)F >nul 2>&1
if not exist prefill mkdir prefill
icacls prefill /inheritance:r /grant:r "%USERNAME%":(OI)(CI)F /grant:r *S-1-5-18:(OI)(CI)F /grant:r *S-1-5-32-544:(OI)(CI)F >nul 2>&1

REM Fichier .env : uniquement les valeurs non sensibles necessaires a Docker, et seulement si elles different des defauts
del /q .env.tmp >nul 2>&1
if not "%PG_USER%"=="dynpharma" echo POSTGRES_USER=%PG_USER%>> .env.tmp
if not "%PG_DB%"=="dynpharma" echo POSTGRES_DB=%PG_DB%>> .env.tmp
if not "%APP_PORT%"=="80" echo APP_PORT=%APP_PORT%>> .env.tmp
if exist .env.tmp (move /y .env.tmp .env >nul & echo .env reduit aux valeurs non sensibles >> "%LOG%") else (del /q .env >nul 2>&1)

docker compose up -d db >> "%LOG%" 2>&1
set /a N=0
:waitdb
docker compose exec -T db pg_isready -U %PG_USER% -d %PG_DB% >nul 2>&1 && goto dbok
set /a N+=1
if %N% GEQ 30 (echo Base injoignable >> "%LOG%" & echo La base de donnees ne repond pas : consultez install.log. > "%STATUS%" & exit /b 1)
timeout /t 2 /nobreak >nul
goto waitdb
:dbok

if not "%LEGACY_SCHEMA%"=="" (
  docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -c "CREATE TABLE IF NOT EXISTS public.local_settings (key VARCHAR(100) PRIMARY KEY, value TEXT, updated_at TIMESTAMPTZ);" >> "%LOG%" 2>&1
  docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -c "INSERT INTO public.local_settings (key, value, updated_at) VALUES ('TENANT_SCHEMA', '%LEGACY_SCHEMA%', now()) ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now();" >> "%LOG%" 2>&1
  docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -c "INSERT INTO public.local_settings (key, value, updated_at) VALUES ('UVICORN_WORKERS', '%LEGACY_WORKERS%', now()) ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now();" >> "%LOG%" 2>&1
  echo Pharmacie %LEGACY_SCHEMA% memorisee en base >> "%LOG%"
)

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
echo Le serveur ne repond pas apres 10 min : consultez "Journal du serveur". > "%STATUS%"
exit /b 1
:apiok
echo Serveur pret sur http://localhost:%APP_PORT% >> "%LOG%"

set INSTALLED=
for /f "usebackq delims=" %%i in (`docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -tAc "SELECT value FROM public.local_settings WHERE key='INSTALLED_AT'" 2^>nul`) do set INSTALLED=%%i
if not "%INSTALLED%"=="" (
  echo Mise a jour terminee. Le serveur est pret : http://localhost:%APP_PORT% > "%STATUS%"
  exit /b 0
)
echo Le serveur est demarre. TERMINEZ L'INSTALLATION dans le navigateur ^(http://localhost:%APP_PORT%^) : l'assistant demande l'identifiant de la pharmacie et le jeton de synchronisation fournis par DynSoft, verifie le jeton sur le cloud, importe la pharmacie puis redemarre. Aucun secret n'est ecrit dans un fichier ^(sauvegardez le dossier deploy\local\secrets^). > "%STATUS%"
exit /b 0
