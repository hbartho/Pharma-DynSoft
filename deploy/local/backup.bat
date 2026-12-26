@echo off
REM Sauvegarde complete de la base locale dans deploy\local\backups, chiffree si le chiffrement est active dans l'application.
setlocal
cd /d "%~dp0"
if not exist backups mkdir backups
docker compose run --rm --no-deps -T --entrypoint python backend scripts/sauvegarde.py creer
if not errorlevel 1 goto fin
if errorlevel 4 if not errorlevel 5 goto fin
REM Version installee plus ancienne, sans ce script : sauvegarde directe, non chiffree
set POSTGRES_USER=dynpharma
set POSTGRES_DB=dynpharma
if exist .env for /f "tokens=1,* delims==" %%a in ('findstr /R "^POSTGRES_USER= ^POSTGRES_DB=" .env') do if not "%%b"=="" set %%a=%%b
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmm"') do set STAMP=%%i
set FILE=dynpharma_%STAMP%.dump
docker compose exec -T db pg_dump -U %POSTGRES_USER% -d %POSTGRES_DB% --format=custom --no-owner --no-privileges -f /backups/%FILE%
if errorlevel 1 (
  echo Echec de la sauvegarde.
) else (
  echo Sauvegarde creee, non chiffree : backups\%FILE%
)
:fin
pause
