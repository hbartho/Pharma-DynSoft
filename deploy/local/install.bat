@echo off
REM Installation / mise a jour de DynPharma en local (Windows - Docker Desktop) - sans fichier .env.
REM Les secrets (mot de passe PostgreSQL, cle de chiffrement) sont generes ici dans secrets\ ; la pharmacie, le jeton cloud
REM et les options sont saisis dans l'assistant web au premier demarrage et enregistres chiffres en base.
setlocal EnableDelayedExpansion
cd /d "%~dp0"

where docker >nul 2>&1
if errorlevel 1 (
  echo Docker Desktop n'est pas installe. Telechargez-le : https://www.docker.com/products/docker-desktop/
  pause
  exit /b 1
)

if not exist secrets mkdir secrets
if not exist backups mkdir backups
if not exist secrets\db_password (
  for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "[guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N')"`) do set PW=%%i
  <nul set /p =!PW!> secrets\db_password
  echo Mot de passe PostgreSQL genere dans secrets\db_password.
)
if not exist secrets\master_key (
  for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "[guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N')"`) do set MK=%%i
  <nul set /p =!MK!> secrets\master_key
  echo Cle de chiffrement generee dans secrets\master_key ^(ne la perdez pas : sans elle, reinstallation depuis le cloud^).
)
icacls secrets /inheritance:r /grant:r "%USERNAME%":(OI)(CI)F /grant:r *S-1-5-18:(OI)(CI)F /grant:r *S-1-5-32-544:(OI)(CI)F >nul 2>&1

REM Ancienne installation configuree par .env : on ne garde que les valeurs non sensibles dont Docker a besoin, le reste est en base
set PG_USER=dynpharma
set PG_DB=dynpharma
set APP_PORT=80
set LEGACY_SCHEMA=
set LEGACY_WORKERS=2
if exist .env (
  for /f "usebackq tokens=1,* delims==" %%a in (".env") do (
    if /i "%%a"=="POSTGRES_USER" if not "%%b"=="" set PG_USER=%%b
    if /i "%%a"=="POSTGRES_DB" if not "%%b"=="" set PG_DB=%%b
    if /i "%%a"=="APP_PORT" if not "%%b"=="" set APP_PORT=%%b
    if /i "%%a"=="TENANT_SCHEMA" set LEGACY_SCHEMA=%%b
    if /i "%%a"=="UVICORN_WORKERS" if not "%%b"=="" set LEGACY_WORKERS=%%b
    if /i "%%a"=="POSTGRES_PASSWORD" if not "%%b"=="" <nul set /p =%%b> secrets\db_password
  )
  findstr /B /C:"POSTGRES_USER=" /C:"POSTGRES_DB=" /C:"APP_PORT=" .env > .env.tmp 2>nul
  for %%F in (.env.tmp) do if %%~zF GTR 0 (
    move /y .env.tmp .env >nul
    echo Fichier .env reduit aux valeurs non sensibles ^(utilisateur/nom de base, port^).
  ) else (
    del /q .env.tmp .env >nul 2>&1
    echo Fichier .env supprime ^(plus necessaire^).
  )
)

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

if not "%LEGACY_SCHEMA%"=="" (
  docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -c "CREATE TABLE IF NOT EXISTS public.local_settings (key VARCHAR(100) PRIMARY KEY, value TEXT, updated_at TIMESTAMPTZ);" >nul
  docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -c "INSERT INTO public.local_settings (key, value, updated_at) VALUES ('TENANT_SCHEMA', '%LEGACY_SCHEMA%', now()) ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now();" >nul
  docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -c "INSERT INTO public.local_settings (key, value, updated_at) VALUES ('UVICORN_WORKERS', '%LEGACY_WORKERS%', now()) ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now();" >nul
  echo Pharmacie %LEGACY_SCHEMA% enregistree en base ^(le .env n'est plus utilise pour la configuration^).
)

REM Premiere installation : identifiant du commerce, nom de la base, jeton et options (pre-remplissent l'assistant web)
if not exist prefill mkdir prefill
icacls prefill /inheritance:r /grant:r "%USERNAME%":(OI)(CI)F /grant:r *S-1-5-18:(OI)(CI)F /grant:r *S-1-5-32-544:(OI)(CI)F >nul 2>&1
set ALREADY=
for /f "usebackq delims=" %%i in (`docker compose exec -T db psql -U %PG_USER% -d %PG_DB% -tAc "SELECT value FROM public.local_settings WHERE key='INSTALLED_AT'" 2^>nul`) do set ALREADY=%%i
if "%ALREADY%"=="" if "%LEGACY_SCHEMA%"=="" if not exist prefill\setup.env call :askprefill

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
echo.
if not "%INSTALLED%"=="" (
  echo DynPharma est a jour et demarre.
) else (
  echo DynPharma est demarre : TERMINEZ L'INSTALLATION dans le navigateur.
  echo   ^> Ouvrez http://localhost:%APP_PORT% : l'assistant demande l'identifiant de la pharmacie et le jeton de synchronisation
  echo     ^(fournis par DynSoft dans /platform^), verifie le jeton sur le cloud, importe la pharmacie puis redemarre.
  start http://localhost:%APP_PORT%
)
echo   Sur ce PC : http://localhost:%APP_PORT%
echo   Depuis un autre poste du reseau : http://ADRESSE_IP_DE_CE_PC:%APP_PORT%   (voir ipconfig)
echo.
echo Journal backend : docker compose logs -f backend
pause
exit /b 0

:askprefill
echo.
echo === Parametres du commerce (fournis par DynSoft, Entree pour saisir plus tard dans le navigateur) ===
set P_SLUG=
set P_SCHEMA=
set P_HOUR=4
set P_IMPORT=N
set P_2FA=N
set /p P_SLUG=Identifiant du commerce (CLOUD_SYNC_SLUG, ex. test) : 
set /p P_SCHEMA=Nom de la base (TENANT_SCHEMA, ex. t_test) : 
for /f "usebackq delims=" %%t in (`powershell -NoProfile -Command "$s=Read-Host 'Jeton de synchronisation (masque)' -AsSecureString; [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))"`) do set P_TOKEN=%%t
set /p P_HOUR=Heure de remontee vers le cloud (0-23) [4] : 
set /p P_IMPORT=Import automatique au demarrage (o/N) : 
set /p P_2FA=Double authentification par SMS (o/N) : 
set IMP=0
if /i "%P_IMPORT:~0,1%"=="o" set IMP=1
set TFA=0
if /i "%P_2FA:~0,1%"=="o" set TFA=1
(
  echo CLOUD_SYNC_SLUG=%P_SLUG%
  echo TENANT_SCHEMA=%P_SCHEMA%
  echo CLOUD_SYNC_TOKEN=%P_TOKEN%
  echo CLOUD_SYNC_HOUR=%P_HOUR%
  echo CLOUD_IMPORT_ON_START=%IMP%
  echo TWO_FACTOR_SMS=%TFA%
) > prefill\setup.env
set P_TOKEN=
echo Parametres enregistres ^(prefill\setup.env, supprime automatiquement apres l'installation^).
exit /b 0
