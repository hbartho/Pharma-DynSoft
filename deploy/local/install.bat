@echo off
REM Installation / mise a jour de DynPharma - DynShop en local (Windows - Docker Desktop).
REM Parametres dans .env (copie de env.example.txt) : les valeurs sensibles sont copiees chiffrees en base au demarrage
REM puis effacees du .env. Une valeur vide conserve la valeur existante en base.
setlocal EnableDelayedExpansion
cd /d "%~dp0"

where docker >nul 2>&1
if errorlevel 1 (
  echo Docker Desktop n'est pas installe. Telechargez-le : https://www.docker.com/products/docker-desktop/
  pause
  exit /b 1
)

set DB_EXISTS=0
docker volume inspect dynpharma_pgdata >nul 2>&1 && set DB_EXISTS=1

if not exist .env (
  copy /y env.example.txt .env >nul
  if "%DB_EXISTS%"=="1" powershell -NoProfile -Command "(Get-Content .env) -replace '^POSTGRES_USER=.*','POSTGRES_USER=dynpharma' -replace '^POSTGRES_DB=.*','POSTGRES_DB=dynpharma' | Set-Content -Encoding ASCII .env"
  echo Fichier .env cree depuis env.example.txt.
  echo Completez-le ^(TENANT_SCHEMA, CLOUD_SYNC_SLUG, CLOUD_SYNC_TOKEN, SUPERADMIN_EMAIL / PASSWORD...^) puis relancez install.bat.
  echo Mise a jour : laissez vide ce qui ne change pas ^(la valeur en base est conservee^).
  notepad .env
  pause
  exit /b 0
)

set PG_USER=
set PG_DB=
set APP_PORT=
for /f "usebackq tokens=1,* delims==" %%a in (".env") do (
  if /i "%%a"=="POSTGRES_USER" set PG_USER=%%b
  if /i "%%a"=="POSTGRES_DB" set PG_DB=%%b
  if /i "%%a"=="APP_PORT" set APP_PORT=%%b
)
if "%PG_USER%"=="" (set PG_USER=postgres& if "%DB_EXISTS%"=="1" set PG_USER=dynpharma)
if "%PG_DB%"=="" (set PG_DB=postgres& if "%DB_EXISTS%"=="1" set PG_DB=dynpharma)
if "%APP_PORT%"=="" set APP_PORT=80
set POSTGRES_USER=%PG_USER%
set POSTGRES_DB=%PG_DB%

if not exist backups mkdir backups
REM Mot de passe BD et cle maitre : volume Docker dynpharma_secrets (generes au 1er demarrage par le service secrets-init).
REM Ancienne installation : le dossier secrets\ est repris dans le volume puis supprime du disque.
if exist secrets\master_key (
  docker compose run --rm --no-deps -v "%cd%\secrets:/legacy:ro" secrets-init
  docker compose run --rm --no-deps --entrypoint sh secrets-init -c "test -s /secrets/db_password && test -s /secrets/master_key" && (rmdir /s /q secrets & echo Dossier secrets transfere dans Docker puis supprime du disque)
)
icacls .env /inheritance:r /grant:r "%USERNAME%":F /grant:r *S-1-5-18:F /grant:r *S-1-5-32-544:F >nul 2>&1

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
  echo La base de donnees ne repond pas ^(POSTGRES_USER / POSTGRES_DB ou volume Docker dynpharma_secrets supprime apres une premiere installation ?^).
  pause
  exit /b 1
)
timeout /t 2 /nobreak >nul
goto waitdb
:dbok
call fix-db-user.bat
set POSTGRES_USER=%PG_USER%
set POSTGRES_DB=%PG_DB%

echo Construction des images et demarrage (premiere fois : 5 a 15 minutes, import du commerce compris)...
REM Identifiant de ce passage : CLOUD_IMPORT_ON_START=1 reimporte le commerce une fois par installation / mise a jour
powershell -NoProfile -Command "$id=Get-Date -Format yyyyMMddHHmmss; $l=@(Get-Content .env | Where-Object { $_ -notmatch '^INSTALL_RUN_ID=' }); $l+='INSTALL_RUN_ID='+$id; $l | Set-Content -Encoding ASCII .env"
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
if %N% GEQ 120 goto apiok
timeout /t 5 /nobreak >nul
goto waitapi
:apiok

set INSTALLED=
for /f "usebackq delims=" %%i in (`docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -tAc "SELECT value FROM public.local_settings WHERE key='INSTALLED_AT'" 2^>nul`) do set INSTALLED=%%i
echo.
if not "%INSTALLED%"=="" (
  powershell -NoProfile -Command "$k='JWT_SECRET_KEY','SUPERADMIN_PASSWORD','CLOUD_SYNC_TOKEN','ORANGE_SMS_CLIENT_ID','ORANGE_SMS_CLIENT_SECRET','SUPER_ADMIN_PHONE','POSTGRES_PASSWORD','LOCAL_MASTER_KEY'; (Get-Content .env) | ForEach-Object { $l=$_; foreach($x in $k){ if($l -match ('^'+$x+'=')){ $l=$x+'=' } }; $l } | Set-Content -Encoding ASCII .env"
  echo DynPharma - DynShop est installe / a jour et demarre. Valeurs sensibles effacees du .env ^(conservees chiffrees en base^).
  call :cloudcheck
) else (
  echo DynPharma - DynShop est demarre mais le commerce n'est pas encore installe.
  echo   ^> .env incomplet ou refuse par le cloud ^(voir : docker compose logs backend^).
  echo   ^> Corrigez le .env puis relancez install.bat, ou terminez dans l'assistant web.
  start http://localhost:%APP_PORT%
)
echo   Sur ce PC : http://localhost:%APP_PORT%
echo   Depuis un autre poste du reseau : http://ADRESSE_IP_DE_CE_PC:%APP_PORT%   (voir ipconfig)
echo.
echo Journal backend : docker compose logs -f backend
pause
exit /b 0

:cloudcheck
REM Test systematique de la synchro cloud (jeton dechiffre en base)
set CLOUD_MSG=
for /f "usebackq tokens=1,* delims=|" %%a in (`docker compose exec -T backend python scripts/local_install.py check-cloud 2^>nul`) do (
  if "%%a"=="OK" set CLOUD_MSG=%%b
  if "%%a"=="ERR" set CLOUD_MSG=ECHEC synchro cloud : %%b
)
if "!CLOUD_MSG!"=="" set CLOUD_MSG=ECHEC synchro cloud : test impossible (backend injoignable)
echo !CLOUD_MSG!
exit /b 0
