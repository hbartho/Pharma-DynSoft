@echo off
REM Lance (ou met a jour) DynPharma - DynShop apres l'installation.
REM Le .env (deploy\local\.env) est ecrit par l'installateur avec les valeurs saisies ; une valeur vide conserve la valeur en base.
REM Apres installation reussie, les valeurs sensibles sont effacees du .env (elles restent chiffrees en base).
setlocal EnableDelayedExpansion
cd /d "%~dp0deploy\local"
set LOG=%~dp0install.log
set STATUS=%~dp0import-status.txt
if exist "%STATUS%" del "%STATUS%"
echo ==== %date% %time% post-install ==== >> "%LOG%"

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

set PG_USER=postgres
set PG_DB=postgres
set APP_PORT=80
if exist .env (
  for /f "usebackq tokens=1,* delims==" %%a in (".env") do (
    if /i "%%a"=="POSTGRES_USER" if not "%%b"=="" set PG_USER=%%b
    if /i "%%a"=="POSTGRES_DB" if not "%%b"=="" set PG_DB=%%b
    if /i "%%a"=="APP_PORT" if not "%%b"=="" set APP_PORT=%%b
  )
)
echo Base %PG_DB% / utilisateur %PG_USER% / port %APP_PORT% >> "%LOG%"

if not exist backups mkdir backups
REM Mot de passe BD et cle maitre : volume Docker dynpharma_secrets (generes au 1er demarrage par le service secrets-init).
REM Ancienne installation : le dossier secrets\ est repris dans le volume puis supprime du disque.
if exist secrets\master_key (
  docker compose run --rm --no-deps -v "%cd%\secrets:/legacy:ro" secrets-init >> "%LOG%" 2>&1
  docker compose run --rm --no-deps --entrypoint sh secrets-init -c "test -s /secrets/db_password && test -s /secrets/master_key" >> "%LOG%" 2>&1 && (rmdir /s /q secrets & echo Dossier secrets transfere dans Docker puis supprime du disque >> "%LOG%")
)
if exist .env icacls .env /inheritance:r /grant:r "%USERNAME%":F /grant:r *S-1-5-18:F /grant:r *S-1-5-32-544:F >nul 2>&1

docker compose up -d db >> "%LOG%" 2>&1
set /a N=0
:waitdb
docker compose exec -T db pg_isready -U %PG_USER% -d %PG_DB% >nul 2>&1 && goto dbok
set /a N+=1
if %N% GEQ 30 (echo Base injoignable >> "%LOG%" & echo La base de donnees ne repond pas ^(utilisateur ou nom de base modifie ?^) : consultez install.log. > "%STATUS%" & exit /b 1)
timeout /t 2 /nobreak >nul
goto waitdb
:dbok
call fix-db-user.bat >> "%LOG%" 2>&1
echo Base utilisee : %PG_DB% / utilisateur %PG_USER% >> "%LOG%"

REM Identifiant de ce passage d'installateur : CLOUD_IMPORT_ON_START=1 reimporte le commerce une fois par installation / mise a jour
powershell -NoProfile -Command "$id=Get-Date -Format yyyyMMddHHmmss; $l=@(Get-Content .env | Where-Object { $_ -notmatch '^INSTALL_RUN_ID=' }); $l+='INSTALL_RUN_ID='+$id; $l | Set-Content -Encoding ASCII .env" >> "%LOG%" 2>&1
docker compose up -d --build >> "%LOG%" 2>&1
if errorlevel 1 (echo Echec docker compose up >> "%LOG%" & echo Echec du demarrage des conteneurs : consultez install.log. > "%STATUS%" & exit /b 1)

REM Premiere installation : le backend verifie le jeton et importe le commerce avant de repondre (jusqu'a 20 min)
set /a N=0
:waitapi
curl -fsS http://localhost:%APP_PORT%/api/health >nul 2>&1 && goto apiok
set /a N+=1
if %N% GEQ 240 goto apifail
timeout /t 5 /nobreak >nul
goto waitapi
:apifail
echo API non joignable apres 20 min >> "%LOG%"
docker compose logs --no-color --tail 60 backend >> "%LOG%" 2>&1
echo Le serveur ne repond pas apres 20 min : consultez "Journal du serveur". > "%STATUS%"
exit /b 1
:apiok
echo Serveur pret sur http://localhost:%APP_PORT% >> "%LOG%"

set INSTALLED=
for /f "usebackq delims=" %%i in (`docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -tAc "SELECT value FROM public.local_settings WHERE key='INSTALLED_AT'" 2^>nul`) do set INSTALLED=%%i
if not "%INSTALLED%"=="" (
  powershell -NoProfile -Command "$k='JWT_SECRET_KEY','SUPERADMIN_PASSWORD','CLOUD_SYNC_TOKEN','ORANGE_SMS_CLIENT_ID','ORANGE_SMS_CLIENT_SECRET','SUPER_ADMIN_PHONE','POSTGRES_PASSWORD','LOCAL_MASTER_KEY'; (Get-Content .env) | ForEach-Object { $l=$_; foreach($x in $k){ if($l -match ('^'+$x+'=')){ $l=$x+'=' } }; $l } | Set-Content -Encoding ASCII .env" >> "%LOG%" 2>&1
  echo Valeurs sensibles effacees du .env ^(chiffrees en base^) >> "%LOG%"
  goto cloudcheck
)
docker compose logs --no-color --tail 30 backend >> "%LOG%" 2>&1
echo Le serveur est demarre mais le commerce n'est pas installe ^(valeurs manquantes ou refusees par le cloud, voir install.log^). Terminez dans l'assistant du navigateur ^(http://localhost:%APP_PORT%^) ou relancez l'installateur avec les bonnes valeurs. > "%STATUS%"
exit /b 0

:cloudcheck
REM Test systematique de la synchro cloud (jeton dechiffre en base)
set CLOUD_MSG=
for /f "usebackq tokens=1,* delims=|" %%a in (`docker compose exec -T backend python scripts/local_install.py check-cloud 2^>nul`) do (
  if "%%a"=="OK" set CLOUD_MSG=%%b
  if "%%a"=="ERR" set CLOUD_MSG=ECHEC synchro cloud : %%b
)
if "!CLOUD_MSG!"=="" set CLOUD_MSG=ECHEC synchro cloud : test impossible (backend injoignable)
echo !CLOUD_MSG! >> "%LOG%"
(echo Installation / mise a jour terminee. Le serveur est pret : http://localhost:%APP_PORT%& echo !CLOUD_MSG!) > "%STATUS%"
exit /b 0
