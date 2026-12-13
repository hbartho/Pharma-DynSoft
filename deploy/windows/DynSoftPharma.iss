; Installateur Windows DynPharma - DynShop (Inno Setup 6) - serveur local d'une pharmacie ou d'une boutique (Docker Desktop requis)
; Compilation : iscc DynSoftPharma.iss /DAppVersion=1.2.0   (ou via GitHub Actions : .github/workflows/build-installer.yml)

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "DynPharma - DynShop"
#define AppPublisher "DynSoft"
#define AppURL "https://dynpharmagn.com"
#define RepoRoot "..\.."

[Setup]
AppId={{7E1C4C8B-2B6D-4F0A-9A5B-3C9D1E2F4A61}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
DefaultDirName=C:\DynSoftPharma
DisableDirPage=no
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=Setup-DynPharma-DynShop-{#AppVersion}
SetupIconFile=dynsoft.ico
WizardImageFile=wizard-large.bmp,wizard-large-2x.bmp
WizardSmallImageFile=wizard-small.bmp,wizard-small-2x.bmp
WizardImageStretch=no
WizardImageBackColor=$FFFFFF
UninstallDisplayIcon={app}\dynsoft.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=no
UsePreviousAppDir=yes

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Files]
Source: "{#RepoRoot}\deploy\local\*"; DestDir: "{app}\deploy\local"; Excludes: ".env,backups\*,secrets\*,*.pdf"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#RepoRoot}\deploy\local\GUIDE_INSTALLATION_LOCALE.pdf"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#RepoRoot}\backend\*"; DestDir: "{app}\backend"; Excludes: ".env,__pycache__,*.pyc,venv,.venv,tests,*.log"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#RepoRoot}\frontend\*"; DestDir: "{app}\frontend"; Excludes: ".env,node_modules,build,.cache"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "scripts\*.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "dynsoft.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "check_cloud.py"; Flags: dontcopy

[InstallDelete]
; Ancien raccourci « DynPharma » remplacé par « DynPharma - DynShop »
Type: files; Name: "{autodesktop}\DynPharma.lnk"

[Dirs]
Name: "{app}\deploy\local\backups"; Flags: uninsneveruninstall

[Icons]
Name: "{group}\Ouvrir {#AppName}"; Filename: "{app}\ouvrir.bat"; IconFilename: "{app}\dynsoft.ico"
Name: "{group}\Démarrer le serveur"; Filename: "{app}\demarrer.bat"; IconFilename: "{app}\dynsoft.ico"
Name: "{group}\Arrêter le serveur"; Filename: "{app}\arreter.bat"; IconFilename: "{app}\dynsoft.ico"
Name: "{group}\Sauvegarder la base"; Filename: "{app}\deploy\local\backup.bat"; WorkingDir: "{app}\deploy\local"
Name: "{group}\Importer depuis le cloud"; Filename: "{app}\deploy\local\importer-depuis-cloud.bat"; WorkingDir: "{app}\deploy\local"
Name: "{group}\Journal du serveur"; Filename: "{app}\journal.bat"
Name: "{group}\Guide d'installation (PDF)"; Filename: "{app}\GUIDE_INSTALLATION_LOCALE.pdf"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\ouvrir.bat"; IconFilename: "{app}\dynsoft.ico"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"; GroupDescription: "Raccourcis :"

[Run]
Filename: "{app}\post-install.bat"; BeforeInstall: WriteEnvFile; StatusMsg: "Construction des conteneurs, vérification du jeton et import du commerce (5 à 20 min la première fois)..."; Flags: runhidden waituntilterminated; Check: DockerAvailable
Filename: "{app}\ouvrir.bat"; Description: "Ouvrir {#AppName} dans le navigateur"; Flags: postinstall nowait skipifsilent; Check: DockerAvailable

[UninstallRun]
Filename: "{app}\desinstaller.bat"; Parameters: "{code:UninstallMode}"; Flags: runhidden waituntilterminated; RunOnceId: "StopContainers"

[Code]
{ Toutes les valeurs du .env sont demandées ici, à l'installation comme à la mise à jour.
  1re installation : cases pré-remplies avec les valeurs par défaut. Mise à jour : cases vides = valeur existante conservée
  (en base pour les paramètres de l'application, dans le .env pour le port / l'utilisateur / le nom de la base).
  Le .env est écrit dans deploy\local ; après installation réussie, post-install.bat en efface les valeurs sensibles
  (copiées chiffrées en base). Mot de passe PostgreSQL et clé maître : volume Docker dynpharma_secrets (générés). }
var
  NetPage, ShopPage, SecPage, SmsPage: TInputQueryWizardPage;
  RecapPage: TOutputMsgMemoWizardPage;
  HasDocker, IsUpdate: Boolean;

function DockerAvailable: Boolean;
begin
  Result := HasDocker;
end;

function DbExists: Boolean;
var
  ResultCode: Integer;
begin
  Result := HasDocker and Exec(ExpandConstant('{cmd}'), '/c docker volume inspect dynpharma_pgdata', '', SW_HIDE, ewWaitUntilTerminated, ResultCode) and (ResultCode = 0);
end;

function InitializeSetup: Boolean;
var
  ResultCode: Integer;
begin
  HasDocker := Exec(ExpandConstant('{cmd}'), '/c docker --version', '', SW_HIDE, ewWaitUntilTerminated, ResultCode) and (ResultCode = 0);
  Result := True;
  if not HasDocker then
    Result := MsgBox('Docker Desktop n''est pas installé (ou pas dans le PATH).' + #13#10 +
      'Téléchargez-le : https://www.docker.com/products/docker-desktop/' + #13#10#13#10 +
      'Les fichiers seront copiés, mais le serveur ne sera pas démarré. Continuer ?', mbConfirmation, MB_YESNO) = IDYES;
end;

procedure Def(Page: TInputQueryWizardPage; Index: Integer; Value: String);
begin
  if not IsUpdate then Page.Values[Index] := Value;
end;

procedure InitializeWizard;
var
  Hint: String;
begin
  IsUpdate := DbExists;
  if IsUpdate then
    Hint := 'MISE À JOUR : laissez vide ce qui ne change pas (la valeur existante est conservée).'
  else
    Hint := 'PREMIÈRE INSTALLATION : valeurs par défaut pré-remplies, à compléter.';

  NetPage := CreateInputQueryPage(wpSelectDir, 'Réseau et base de données', 'Port d''accès et base PostgreSQL locale',
    Hint + #13#10 + 'Port 80 = http://localhost (et http://ADRESSE_IP_DU_PC depuis les autres postes). ' +
    'Ne changez pas l''utilisateur ni le nom de la base d''une installation existante.');
  NetPage.Add('Port (APP_PORT) :', False);
  NetPage.Add('Utilisateur PostgreSQL (POSTGRES_USER) :', False);
  NetPage.Add('Nom de la base PostgreSQL (POSTGRES_DB) :', False);
  NetPage.Add('Processus serveur (UVICORN_WORKERS, 1 à 8) :', False);
  NetPage.Add('Dépôt GitHub des versions (GITHUB_REPO, propriétaire/dépôt) :', False);
  Def(NetPage, 0, '80'); Def(NetPage, 1, 'postgres'); Def(NetPage, 2, 'postgres'); Def(NetPage, 3, '2'); Def(NetPage, 4, 'hbartho/Pharma-DynSoft');

  ShopPage := CreateInputQueryPage(NetPage.ID, 'Commerce et synchronisation cloud', 'Pharmacie ou boutique reliée à ce serveur',
    Hint + #13#10 + 'Identifiant et jeton fournis par DynSoft (plateforme cloud → commerce → jeton). Le jeton est vérifié sur le cloud avant l''import.');
  ShopPage.Add('Nom de la base du commerce (TENANT_SCHEMA, ex. t_test) :', False);
  ShopPage.Add('Adresse du cloud (CLOUD_SYNC_URL) :', False);
  ShopPage.Add('Identifiant du commerce (CLOUD_SYNC_SLUG, ex. test) :', False);
  ShopPage.Add('Jeton de synchronisation (CLOUD_SYNC_TOKEN) :', True);
  ShopPage.Add('Heure de remontée vers le cloud (CLOUD_SYNC_HOUR, 0 à 23) :', False);
  ShopPage.Add('Réimporter le commerce depuis le cloud à cette installation / mise à jour (CLOUD_IMPORT_ON_START, 0 ou 1 — 1 remplace les données locales) :', False);
  Def(ShopPage, 1, 'https://dynpharmagn.com'); Def(ShopPage, 4, '4'); Def(ShopPage, 5, '0');

  SecPage := CreateInputQueryPage(ShopPage.ID, 'Comptes et sécurité', 'Super administrateur local et clé de session',
    Hint + #13#10 + 'Clé de session vide à la 1re installation = générée automatiquement. Ces valeurs sont chiffrées en base puis effacées du .env.');
  SecPage.Add('Clé de session (JWT_SECRET_KEY) :', True);
  SecPage.Add('Email du super admin (SUPERADMIN_EMAIL) :', False);
  SecPage.Add('Mot de passe du super admin (SUPERADMIN_PASSWORD, 8 caractères min.) :', True);
  SecPage.Add('Téléphone du super admin pour la 2FA (SUPER_ADMIN_PHONE, +224...) :', False);

  SmsPage := CreateInputQueryPage(SecPage.ID, 'Double authentification par SMS', 'Fournisseur et identifiants Orange SMS',
    Hint + #13#10 + 'Identifiants Orange : chiffrés en base puis effacés du .env.');
  SmsPage.Add('Activer la 2FA par SMS (TWO_FACTOR_SMS, 0 ou 1) :', False);
  SmsPage.Add('Fournisseur SMS (TWO_FACTOR_SMS_PROVIDER) :', False);
  SmsPage.Add('Client ID Orange (ORANGE_SMS_CLIENT_ID) :', False);
  SmsPage.Add('Client Secret Orange (ORANGE_SMS_CLIENT_SECRET) :', True);
  SmsPage.Add('Expéditeur (ORANGE_SMS_SENDER) :', False);
  Def(SmsPage, 0, '0'); Def(SmsPage, 1, 'orange'); Def(SmsPage, 4, 'tel:+2240000');

  RecapPage := CreateOutputMsgMemoPage(wpInfoAfter, 'Récapitulatif de l''installation',
    'Valeurs enregistrées (les secrets ne sont jamais affichés)',
    'Ce récapitulatif est aussi enregistré dans recapitulatif-installation.txt (dossier d''installation).', '');
end;

function V(Page: TInputQueryWizardPage; Index: Integer): String;
begin
  Result := Trim(Page.Values[Index]);
end;

function IsFlag(Value: String): Boolean;
begin
  Result := (Value = '') or (Value = '0') or (Value = '1');
end;

function InRange(Value: String; Lo, Hi: Integer): Boolean;
var
  N: Integer;
begin
  N := StrToIntDef(Value, -1);
  Result := (Value = '') or ((N >= Lo) and (N <= Hi));
end;

function JsonStr(Json, Key: String): String;
var
  P: Integer;
begin
  Result := '';
  P := Pos('"' + Key + '":', Json);
  if P = 0 then exit;
  Json := Trim(Copy(Json, P + Length(Key) + 3, MaxInt));
  if (Length(Json) > 0) and (Json[1] = '"') then begin
    Json := Copy(Json, 2, MaxInt);
    Result := Copy(Json, 1, Pos('"', Json) - 1);
  end else if Pos('false', Json) = 1 then Result := 'false'
  else if Pos('true', Json) = 1 then Result := 'true';
end;

{ Vérifie le jeton sur le cloud AVANT la copie des fichiers : commerce connu, synchro activée, jeton valide,
  commerce actif et TENANT_SCHEMA identique à celui du cloud. Cloud injoignable : l'utilisateur peut continuer. }
{ Mise à jour, jeton laissé vide : vérification avec le jeton chiffré en base, via le conteneur backend existant. }
function CheckStoredToken: Boolean;
var
  Dir, OutFile, Cmd, Line, Kind, Rest: String;
  Lines: TArrayOfString;
  ResultCode, P: Integer;
begin
  Result := True;
  Dir := WizardDirValue + '\deploy\local';
  if not FileExists(Dir + '\docker-compose.yml') then exit;
  ExtractTemporaryFile('check_cloud.py');
  OutFile := ExpandConstant('{tmp}\check_cloud.txt');
  Cmd := '/c cd /d "' + Dir + '" && docker compose exec -T' +
         ' -e CHECK_URL="' + V(ShopPage, 1) + '" -e CHECK_SLUG="' + Lowercase(V(ShopPage, 2)) + '" -e CHECK_SCHEMA="' + Lowercase(V(ShopPage, 0)) + '"' +
         ' backend python - < "' + ExpandConstant('{tmp}\check_cloud.py') + '" > "' + OutFile + '" 2>nul';
  Line := '';
  if Exec(ExpandConstant('{cmd}'), Cmd, '', SW_HIDE, ewWaitUntilTerminated, ResultCode) and LoadStringsFromFile(OutFile, Lines) then
    for P := 0 to GetArrayLength(Lines) - 1 do
      if (Pos('OK|', Lines[P]) = 1) or (Pos('ERR|', Lines[P]) = 1) or (Pos('NET|', Lines[P]) = 1) then Line := Lines[P];
  if Line = '' then begin
    MsgBox('Serveur local arrêté : impossible de vérifier le jeton enregistré en base.' + #13#10#13#10 +
      '1. Lancez Docker Desktop et attendez qu''il soit prêt.' + #13#10 +
      '2. Démarrez le serveur (raccourci « Démarrer le serveur »).' + #13#10 +
      '3. Cliquez à nouveau sur Suivant.' + #13#10#13#10 +
      'Vous pouvez aussi saisir le jeton de synchronisation dans la case prévue.', mbError, MB_OK);
    Result := False;
    exit;
  end;
  P := Pos('|', Line);
  Kind := Copy(Line, 1, P - 1);
  Rest := Copy(Line, P + 1, MaxInt);
  if Kind = 'OK' then begin
    StringChangeEx(Rest, '|', '  ·  ', True);
    MsgBox('Jeton enregistré en base validé sur le cloud : ' + Rest, mbInformation, MB_OK);
  end else if Kind = 'NET' then begin
    MsgBox(Rest + #13#10#13#10 + 'Vérifiez la connexion Internet de ce PC et l''adresse du cloud, puis cliquez à nouveau sur Suivant.', mbError, MB_OK);
    Result := False;
  end else begin
    MsgBox(Rest + #13#10#13#10 + 'Corrigez les valeurs avant de continuer.', mbError, MB_OK);
    Result := False;
  end;
end;

function CheckCloud: Boolean;
var
  Http: Variant;
  Url, Slug, Schema, Body, Msg, CloudSchema: String;
  Code: Integer;
begin
  Result := True;
  Slug := Lowercase(V(ShopPage, 2));
  if IsUpdate and (V(ShopPage, 3) = '') then begin
    Result := CheckStoredToken;
    exit;
  end;
  if (Slug = '') or (V(ShopPage, 3) = '') then exit;
  Url := V(ShopPage, 1);
  if Url = '' then Url := 'https://dynpharmagn.com';
  while (Length(Url) > 0) and (Url[Length(Url)] = '/') do Url := Copy(Url, 1, Length(Url) - 1);
  Schema := Lowercase(V(ShopPage, 0));
  try
    Http := CreateOleObject('WinHttp.WinHttpRequest.5.1');
    Http.SetTimeouts(10000, 10000, 20000, 20000);
    Http.Open('GET', Url + '/api/cloud-sync/' + Slug + '/license', False);
    Http.SetRequestHeader('X-Sync-Token', V(ShopPage, 3));
    Http.Send('');
    Code := Http.Status;
    Body := Http.ResponseText;
  except
    MsgBox('Cloud injoignable (' + Url + ') : impossible de vérifier le jeton.' + #13#10#13#10 +
      'Vérifiez la connexion Internet de ce PC et l''adresse du cloud (CLOUD_SYNC_URL), puis cliquez à nouveau sur Suivant.', mbError, MB_OK);
    Result := False;
    exit;
  end;
  Msg := '';
  if Code = 401 then Msg := 'Jeton refusé par le cloud pour le commerce « ' + Slug + ' ».'
  else if Code = 404 then Msg := 'Commerce « ' + Slug + ' » inconnu sur le cloud.'
  else if Code = 403 then Msg := 'Synchronisation non activée sur le cloud pour « ' + Slug + ' » (générez le jeton dans /platform).'
  else if Code <> 200 then Msg := 'Réponse inattendue du cloud (' + IntToStr(Code) + ').'
  else begin
    CloudSchema := Lowercase(JsonStr(Body, 'schema'));
    if JsonStr(Body, 'is_active') = 'false' then Msg := 'Le commerce « ' + Slug + ' » est désactivé sur le cloud DynSoft.'
    else if (Schema <> '') and (CloudSchema <> '') and (CloudSchema <> Schema) then
      Msg := 'TENANT_SCHEMA « ' + Schema + ' » ne correspond pas à la base du commerce sur le cloud (« ' + CloudSchema + ' »).';
  end;
  if Msg <> '' then begin
    MsgBox(Msg + #13#10#13#10 + 'Corrigez les valeurs avant de continuer.', mbError, MB_OK);
    Result := False;
    exit;
  end;
  MsgBox('Jeton validé sur le cloud : ' + JsonStr(Body, 'name') + ' (' + Slug + ' → ' + CloudSchema + ')', mbInformation, MB_OK);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = NetPage.ID then begin
    if not InRange(V(NetPage, 0), 1, 65535) then begin MsgBox('Port invalide (1 à 65535).', mbError, MB_OK); Result := False; end
    else if not InRange(V(NetPage, 3), 1, 8) then begin MsgBox('UVICORN_WORKERS : 1 à 8.', mbError, MB_OK); Result := False; end
    else if (V(NetPage, 4) <> '') and ((Pos('/', V(NetPage, 4)) < 2) or (Pos(' ', V(NetPage, 4)) > 0)) then begin
      MsgBox('GITHUB_REPO : format propriétaire/dépôt (ex. hbartho/Pharma-DynSoft).', mbError, MB_OK); Result := False; end
    else if not IsUpdate and ((V(NetPage, 1) = '') or (V(NetPage, 2) = '')) then begin
      MsgBox('Utilisateur et nom de la base PostgreSQL obligatoires à la première installation.', mbError, MB_OK); Result := False; end;
  end;
  if CurPageID = ShopPage.ID then begin
    if not InRange(V(ShopPage, 4), 0, 23) then begin MsgBox('CLOUD_SYNC_HOUR : 0 à 23.', mbError, MB_OK); Result := False; end
    else if not IsFlag(V(ShopPage, 5)) then begin MsgBox('CLOUD_IMPORT_ON_START : 0 ou 1.', mbError, MB_OK); Result := False; end
    else if (V(ShopPage, 2) <> '') and (V(ShopPage, 3) = '') and not IsUpdate then begin
      MsgBox('Saisissez le jeton de synchronisation du commerce (CLOUD_SYNC_TOKEN).', mbError, MB_OK); Result := False; end
    else if not CheckCloud then Result := False
    else if (V(ShopPage, 2) <> '') and (V(ShopPage, 0) = '') and not IsUpdate then begin
      MsgBox('Saisissez aussi le nom de la base du commerce (TENANT_SCHEMA, ex. t_test).', mbError, MB_OK); Result := False; end;
  end;
  if CurPageID = SecPage.ID then begin
    if (V(SecPage, 2) <> '') and (Length(V(SecPage, 2)) < 8) then begin MsgBox('Mot de passe du super admin : 8 caractères minimum.', mbError, MB_OK); Result := False; end
    else if (V(SecPage, 2) <> '') and (V(SecPage, 1) = '') then begin MsgBox('Saisissez l''email du super admin associé au mot de passe.', mbError, MB_OK); Result := False; end;
  end;
  if CurPageID = SmsPage.ID then begin
    if not IsFlag(V(SmsPage, 0)) then begin MsgBox('TWO_FACTOR_SMS : 0 ou 1.', mbError, MB_OK); Result := False; end;
  end;
end;

function OldEnv(Lines: TArrayOfString; Key: String): String;
var
  I: Integer;
begin
  Result := '';
  for I := 0 to GetArrayLength(Lines) - 1 do
    if Pos(Key + '=', Trim(Lines[I])) = 1 then Result := Trim(Copy(Trim(Lines[I]), Length(Key) + 2, MaxInt));
end;

function Keep(Value, Old, Fallback: String): String;
begin
  if Value <> '' then Result := Value
  else if Old <> '' then Result := Old
  else Result := Fallback;
end;

procedure WriteEnvFile;
var
  Path, LegacyDb: String;
  Old: TArrayOfString;
  Content: String;
begin
  Path := ExpandConstant('{app}\deploy\local\.env');
  if not LoadStringsFromFile(Path, Old) then SetArrayLength(Old, 0);
  if IsUpdate then LegacyDb := 'dynpharma' else LegacyDb := 'postgres';
  Content :=
    '# Ecrit par l''installateur DynPharma - DynShop. Valeur vide = valeur existante en base conservee.' + #13#10 +
    'POSTGRES_USER=' + Keep(V(NetPage, 1), OldEnv(Old, 'POSTGRES_USER'), LegacyDb) + #13#10 +
    'POSTGRES_DB=' + Keep(V(NetPage, 2), OldEnv(Old, 'POSTGRES_DB'), LegacyDb) + #13#10 +
    'APP_PORT=' + Keep(V(NetPage, 0), OldEnv(Old, 'APP_PORT'), '80') + #13#10 +
    'UVICORN_WORKERS=' + V(NetPage, 3) + #13#10 +
    'GITHUB_REPO=' + Keep(V(NetPage, 4), OldEnv(Old, 'GITHUB_REPO'), 'hbartho/Pharma-DynSoft') + #13#10 +
    'POSTGRES_HOST=localhost' + #13#10 +
    'POSTGRES_PORT=5432' + #13#10 +
    'POSTGRES_PASSWORD=' + OldEnv(Old, 'POSTGRES_PASSWORD') + #13#10 +
    'LOCAL_MASTER_KEY=' + OldEnv(Old, 'LOCAL_MASTER_KEY') + #13#10 +
    'TWO_FACTOR_SMS_PROVIDER=' + V(SmsPage, 1) + #13#10 +
    'ORANGE_SMS_CLIENT_ID=' + V(SmsPage, 2) + #13#10 +
    'ORANGE_SMS_CLIENT_SECRET=' + V(SmsPage, 3) + #13#10 +
    'ORANGE_SMS_SENDER=' + V(SmsPage, 4) + #13#10 +
    'JWT_SECRET_KEY=' + V(SecPage, 0) + #13#10 +
    'SUPERADMIN_EMAIL=' + Lowercase(V(SecPage, 1)) + #13#10 +
    'SUPERADMIN_PASSWORD=' + V(SecPage, 2) + #13#10 +
    'TENANT_SCHEMA=' + Lowercase(V(ShopPage, 0)) + #13#10 +
    'CLOUD_SYNC_URL=' + V(ShopPage, 1) + #13#10 +
    'CLOUD_SYNC_SLUG=' + Lowercase(V(ShopPage, 2)) + #13#10 +
    'CLOUD_SYNC_TOKEN=' + V(ShopPage, 3) + #13#10 +
    'CLOUD_SYNC_HOUR=' + V(ShopPage, 4) + #13#10 +
    'CLOUD_IMPORT_ON_START=' + V(ShopPage, 5) + #13#10 +
    'TWO_FACTOR_SMS=' + V(SmsPage, 0) + #13#10 +
    'SUPER_ADMIN_PHONE=' + V(SecPage, 3) + #13#10;
  ForceDirectories(ExtractFileDir(Path));
  SaveStringToFile(Path, Content, False);
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  if IsUpdate then
    Result := 'Opération : MISE À JOUR (base conservée ; seules les valeurs saisies remplacent les valeurs existantes)' + NewLine
  else
    Result := 'Opération : PREMIÈRE INSTALLATION' + NewLine +
              Space + 'Le jeton est vérifié sur le cloud puis le commerce est importé automatiquement.' + NewLine;
  if V(ShopPage, 2) <> '' then Result := Result + Space + 'Commerce : ' + V(ShopPage, 2) + '  ·  Base : ' + V(ShopPage, 0) + NewLine;
  if V(NetPage, 0) <> '' then Result := Result + Space + 'Port : ' + V(NetPage, 0) + NewLine;
  Result := Result + Space + 'Les valeurs sensibles sont chiffrées en base puis effacées du .env.' + NewLine + NewLine + MemoDirInfo;
end;

function Shown(Value, Fallback: String): String;
begin
  if Value <> '' then Result := Value else Result := Fallback;
end;

function Secret(Value: String): String;
begin
  if Value <> '' then Result := 'saisi (chiffré en base, effacé du .env)'
  else if IsUpdate then Result := 'inchangé'
  else Result := 'non renseigné';
end;

function YesNo(Value: String): String;
begin
  if Value = '1' then Result := 'oui'
  else if Value = '0' then Result := 'non'
  else Result := 'inchangé';
end;

function BuildRecap: String;
var
  Status: AnsiString;
  Kept, NL, Hour: String;
begin
  NL := #13#10;
  if IsUpdate then Kept := 'inchangé' else Kept := 'non renseigné';
  if V(ShopPage, 4) <> '' then Hour := V(ShopPage, 4) + ' h' else Hour := Kept;
  if IsUpdate then Result := 'Opération : MISE À JOUR' else Result := 'Opération : PREMIÈRE INSTALLATION';
  Result := Result + '  ·  ' + GetDateTimeString('dd/mm/yyyy hh:nn', '/', ':') + NL;
  if LoadStringFromFile(ExpandConstant('{app}\import-status.txt'), Status) and (Trim(Status) <> '') then
    Result := Result + 'Résultat : ' + Trim(Status) + NL
  else if not HasDocker then
    Result := Result + 'Résultat : fichiers copiés, serveur non démarré (Docker Desktop absent).' + NL;
  Result := Result + NL +
    '— Réseau et base' + NL +
    '  Adresse                : http://localhost:' + Shown(V(NetPage, 0), '(port inchangé)') + NL +
    '  Utilisateur PostgreSQL : ' + Shown(V(NetPage, 1), Kept) + NL +
    '  Base PostgreSQL        : ' + Shown(V(NetPage, 2), Kept) + NL +
    '  Processus serveur      : ' + Shown(V(NetPage, 3), Kept) + NL +
    '  Dépôt GitHub           : ' + Shown(V(NetPage, 4), Kept) + NL + NL +
    '— Commerce et cloud' + NL +
    '  Identifiant commerce   : ' + Shown(Lowercase(V(ShopPage, 2)), Kept) + NL +
    '  Base du commerce       : ' + Shown(Lowercase(V(ShopPage, 0)), Kept) + NL +
    '  Adresse du cloud       : ' + Shown(V(ShopPage, 1), Kept) + NL +
    '  Jeton de synchro       : ' + Secret(V(ShopPage, 3)) + NL +
    '  Remontée vers le cloud : ' + Hour + NL +
    '  Import depuis le cloud : ' + YesNo(V(ShopPage, 5)) + NL + NL +
    '— Comptes et sécurité' + NL +
    '  Clé de session (JWT)   : ' + Secret(V(SecPage, 0)) + NL +
    '  Super admin            : ' + Shown(Lowercase(V(SecPage, 1)), Kept) + NL +
    '  Mot de passe super adm.: ' + Secret(V(SecPage, 2)) + NL +
    '  Téléphone 2FA          : ' + Secret(V(SecPage, 3)) + NL + NL +
    '— Double authentification SMS' + NL +
    '  2FA par SMS            : ' + YesNo(V(SmsPage, 0)) + NL +
    '  Fournisseur            : ' + Shown(V(SmsPage, 1), Kept) + NL +
    '  Identifiants Orange    : ' + Secret(V(SmsPage, 2) + V(SmsPage, 3)) + NL +
    '  Expéditeur             : ' + Shown(V(SmsPage, 4), Kept) + NL + NL +
    'Accès depuis les autres postes : http://ADRESSE_IP_DE_CE_PC:' + Shown(V(NetPage, 0), '(port)') + '  (voir ipconfig)' + NL +
    'Mot de passe de la base et clé de chiffrement : conservés dans Docker (volume dynpharma_secrets).' + NL;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Recap: String;
begin
  if CurStep = ssPostInstall then begin
    Recap := BuildRecap;
    RecapPage.RichEditViewer.Lines.Text := Recap;
    SaveStringToFile(ExpandConstant('{app}\recapitulatif-installation.txt'), Recap, False);
  end;
end;

function UninstallMode(Param: String): String;
begin
  if MsgBox('Supprimer aussi la base de données du commerce (pharmacie ou boutique : toutes les ventes, stocks, clients) ?' + #13#10#13#10 +
            'Oui = suppression définitive des données.' + #13#10 +
            'Non = les conteneurs sont arrêtés mais les données sont conservées pour une réinstallation.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    Result := 'purge'
  else
    Result := 'keep';
end;
