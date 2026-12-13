@echo off
REM Reprend dans .env les secrets crees par d'anciennes versions (dossier secrets\) : aucun secret n'est plus genere.
REM POSTGRES_PASSWORD <- secrets\db_password ; LOCAL_MASTER_KEY <- secrets\master_key (relecture des valeurs chiffrees en base)
setlocal DisableDelayedExpansion
cd /d "%~dp0"
call :recover POSTGRES_PASSWORD secrets\db_password
call :recover LOCAL_MASTER_KEY secrets\master_key
findstr /R /B /C:"POSTGRES_PASSWORD=..*" .env >nul 2>&1
if errorlevel 1 (
  echo POSTGRES_PASSWORD manquant dans .env : renseignez le mot de passe de la base ^(celui de la premiere installation si la base existe deja^).
  exit /b 1
)
exit /b 0

:recover
findstr /R /B /C:"%1=..*" .env >nul 2>&1 && exit /b 0
if not exist "%2" exit /b 0
findstr /V /B /C:"%1=" .env > .env.tmp
move /y .env.tmp .env >nul
echo.>> .env
<nul set /p "=%1=" >> .env
type "%2" >> .env
echo.>> .env
echo %1 repris depuis %2
exit /b 0
