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

echo Verification du commerce sur le cloud (TENANT_SCHEMA, CLOUD_SYNC_SLUG, CLOUD_SYNC_TOKEN)...
docker compose build backend
if errorlevel 1 (
  echo Echec de la construction. Verifiez que Docker Desktop est lance et la connexion Internet.
  pause
  exit /b 1
)
docker compose run --rm --no-deps --entrypoint python backend scripts/local_install.py check
if errorlevel 1 (
  echo.
  echo INSTALLATION ARRETEE ^(voir ERREUR ci-dessus^) : jeton vide ou refuse, commerce non reconnu, cloud injoignable,
  echo ou premiere installation sans CLOUD_IMPORT_ON_START=1. Rien n'a ete modifie.
  echo Corrigez le .env ^(TENANT_SCHEMA, CLOUD_SYNC_URL, CLOUD_SYNC_SLUG, CLOUD_SYNC_TOKEN, CLOUD_IMPORT_ON_START^) puis relancez install.bat.
  pause
  exit /b 1
)

echo Construction de la nouvelle version (premiere fois : 5 a 15 minutes)...
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMddHHmmss"') do set APP_BUILD=%%i
docker compose build
if errorlevel 1 (
  echo.
  echo INSTALLATION ARRETEE : la construction de la nouvelle version a echoue ^(connexion Internet ?^).
  echo L'ancienne version, si elle existe, continue de fonctionner. Relancez install.bat.
  pause
  exit /b 1
)
REM Une autre application (ancienne installation lancee depuis un autre dossier) occupe le port : elle est arretee, ses donnees restent
for /f "tokens=1" %%c in ('docker ps --format "{{.ID}} {{.Ports}}" ^| findstr /C:":%APP_PORT%->"') do (
  docker ps -q --filter id=%%c --filter label=com.docker.compose.project=dynpharma | findstr . >nul || (
    echo Arret de l'ancien conteneur %%c qui occupe le port %APP_PORT%
    docker update --restart=no %%c >nul 2>&1
    docker stop %%c >nul 2>&1
  )
)
echo Remplacement de l'ancienne version et demarrage (import du commerce compris)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0preparer-https.ps1"
docker compose up -d --force-recreate --remove-orphans
if errorlevel 1 (
  echo Echec du demarrage ^(port %APP_PORT% ou HTTPS_PORT du .env occupe par un autre logiciel ?^). Voir : docker compose logs
  pause
  exit /b 1
)

echo.
echo Attente du demarrage du backend...
set /a N=0
:waitapi
curl -fsS http://localhost:%APP_PORT%/api/health >nul 2>&1 && goto apiok
curl -s http://localhost:%APP_PORT%/api/health 2>nul | findstr /C:"maintenance" >nul && goto basefail
set /a N+=1
if %N% GEQ 120 goto apiok
timeout /t 5 /nobreak >nul
goto waitapi
:basefail
echo.
echo MISE A JOUR DE LA BASE EN ECHEC : le serveur est arrete pour proteger les donnees, qui n'ont pas ete modifiees.
docker compose logs --no-color --tail 40 backend
echo.
echo Envoyez les lignes ci-dessus a DynSoft. Les caisses deja ouvertes gardent leurs ventes hors ligne.
pause
exit /b 1
:apiok

set SERVED=
for /f "usebackq delims=" %%v in (`curl -fsS http://localhost:%APP_PORT%/version.txt 2^>nul`) do set SERVED=%%v
if not "%SERVED%"=="%APP_BUILD%" (
  echo.
  echo ATTENTION : http://localhost:%APP_PORT% n'affiche pas la version qui vient d'etre construite.
  echo Un autre logiciel ou une ancienne installation repond sur le port %APP_PORT%. Voir : docker ps
  pause
  exit /b 1
)
echo Nouvelle version en service ^(construction %APP_BUILD%^).

set INSTALLED=
for /f "usebackq delims=" %%i in (`docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -tAc "SELECT value FROM public.local_settings WHERE key='INSTALLED_AT'" 2^>nul`) do set INSTALLED=%%i
echo.
if not "%INSTALLED%"=="" (
  powershell -NoProfile -Command "$k='JWT_SECRET_KEY','SUPERADMIN_PASSWORD','CLOUD_SYNC_TOKEN','ORANGE_SMS_CLIENT_ID','ORANGE_SMS_CLIENT_SECRET','SUPER_ADMIN_PHONE','POSTGRES_PASSWORD'; (Get-Content .env) | ForEach-Object { $l=$_; foreach($x in $k){ if($l -match ('^'+$x+'=')){ $l=$x+'=' } }; $l } | Set-Content -Encoding ASCII .env"
  echo DynPharma - DynShop est installe / a jour et demarre. Valeurs sensibles effacees du .env ^(conservees chiffrees en base^).
) else (
  echo DynPharma - DynShop est demarre mais le commerce n'est pas encore installe.
  echo   ^> .env incomplet ou refuse par le cloud ^(voir : docker compose logs backend^).
  echo   ^> Corrigez le .env puis relancez install.bat.
)
call activer-https.bat apres-install
echo.
echo   Sur ce PC : http://localhost:%APP_PORT%
echo   Depuis un autre poste du reseau : adresses https ci-dessus, apres avoir lance installer-certificat.bat sur ce poste
echo.
echo Journal backend : docker compose logs -f backend
pause
exit /b 0
