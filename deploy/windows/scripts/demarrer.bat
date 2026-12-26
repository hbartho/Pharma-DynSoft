@echo off
REM Demarre les conteneurs DynPharma - DynShop (apres un arret manuel ou si Docker Desktop vient d'etre lance)
cd /d "%~dp0deploy\local"
docker info >nul 2>&1
if errorlevel 1 (
  echo Docker Desktop n'est pas lance. Ouvrez Docker Desktop, attendez qu'il soit pret, puis relancez.
  if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
  if not "%1"=="nopause" pause
  exit /b 1
)
REM Adresse IP changee depuis le dernier demarrage : le certificat HTTPS est refait
if exist .env powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy\local\preparer-https.ps1"
docker compose up -d
set APP_PORT=
if exist .env for /f "tokens=1,* delims==" %%a in ('findstr /B "APP_PORT=" .env') do set APP_PORT=%%b
if "%APP_PORT%"=="" set APP_PORT=80
echo Attente du serveur...
set /a N=0
:wait
curl -fsS http://localhost:%APP_PORT%/api/health >nul 2>&1 && goto ok
curl -s http://localhost:%APP_PORT%/api/health 2>nul | findstr /C:"maintenance" >nul && (echo La mise a jour de la base a echoue : serveur arrete, donnees non modifiees. Envoyez le "Journal du serveur" a DynSoft. & if not "%1"=="nopause" pause & exit /b 1)
set /a N+=1
if %N% GEQ 60 (echo Le serveur ne repond pas. Consultez "Journal du serveur". & if not "%1"=="nopause" pause & exit /b 1)
timeout /t 3 /nobreak >nul
goto wait
:ok
echo DynPharma - DynShop est pret : http://localhost:%APP_PORT%
if not "%1"=="nopause" pause
