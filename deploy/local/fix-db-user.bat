@echo off
REM Garde l'utilisateur / le nom de base reellement presents dans une base existante (ex. ancienne installation "dynpharma").
REM A lancer depuis deploy\local, base demarree. Corrige POSTGRES_USER / POSTGRES_DB dans .env si besoin.
REM Variables en sortie : PG_USER, PG_DB (a recuperer par "call" depuis un autre script).
setlocal EnableDelayedExpansion
set CUR_USER=postgres
set CUR_DB=postgres
if exist .env for /f "usebackq tokens=1,* delims==" %%a in (".env") do (
  if /i "%%a"=="POSTGRES_USER" if not "%%b"=="" set CUR_USER=%%b
  if /i "%%a"=="POSTGRES_DB" if not "%%b"=="" set CUR_DB=%%b
)
set REAL_USER=
for %%u in (!CUR_USER! dynpharma postgres) do (
  if "!REAL_USER!"=="" (
    docker compose exec -T db psql -U %%u -d postgres -tAc "select 1" >nul 2>&1 && set REAL_USER=%%u
  )
)
if "!REAL_USER!"=="" (
  echo Utilisateur de la base introuvable : .env non modifie.
  endlocal & set PG_USER=%CUR_USER%& set PG_DB=%CUR_DB%
  exit /b 1
)
set REAL_DB=
for %%d in (!CUR_DB! dynpharma postgres) do (
  if "!REAL_DB!"=="" (
    for /f "usebackq delims=" %%x in (`docker compose exec -T db psql -U !REAL_USER! -d postgres -tAc "select 1 from pg_database where datname='%%d'"`) do if "%%x"=="1" set REAL_DB=%%d
  )
)
if "!REAL_DB!"=="" set REAL_DB=postgres
if /i not "!REAL_USER!"=="!CUR_USER!" set CHANGED=1
if /i not "!REAL_DB!"=="!CUR_DB!" set CHANGED=1
if "!CHANGED!"=="1" (
  if not exist .env type nul > .env
  powershell -NoProfile -Command "$u='!REAL_USER!'; $d='!REAL_DB!'; $l=@(Get-Content .env); if(-not ($l -match '^POSTGRES_USER=')){$l+='POSTGRES_USER='}; if(-not ($l -match '^POSTGRES_DB=')){$l+='POSTGRES_DB='}; $l | ForEach-Object { if($_ -match '^POSTGRES_USER='){'POSTGRES_USER='+$u} elseif($_ -match '^POSTGRES_DB='){'POSTGRES_DB='+$d} else {$_} } | Set-Content -Encoding ASCII .env"
  echo Base existante : utilisateur !REAL_USER! / base !REAL_DB! conserves ^(.env corrige, au lieu de !CUR_USER! / !CUR_DB!^).
)
endlocal & set PG_USER=%REAL_USER%& set PG_DB=%REAL_DB%
exit /b 0
