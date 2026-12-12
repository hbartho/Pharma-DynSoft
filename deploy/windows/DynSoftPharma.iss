; Installateur Windows DynPharma (Inno Setup 6) - serveur local d'une pharmacie (Docker Desktop requis)
; Compilation : iscc DynSoftPharma.iss /DAppVersion=1.2.0   (ou via GitHub Actions : .github/workflows/build-installer.yml)

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "DynPharma"
#define AppPublisher "DynSoft"
#define AppURL "https://pharmacy-deploy.emergent.host"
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
OutputBaseFilename=Setup-DynSoftPharma-{#AppVersion}
SetupIconFile=dynsoft.ico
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
Source: "{#RepoRoot}\deploy\local\*"; DestDir: "{app}\deploy\local"; Excludes: ".env,backups\*,secrets\*,prefill\*,*.pdf"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#RepoRoot}\deploy\local\GUIDE_INSTALLATION_LOCALE.pdf"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#RepoRoot}\backend\*"; DestDir: "{app}\backend"; Excludes: ".env,__pycache__,*.pyc,venv,.venv,tests,*.log"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#RepoRoot}\frontend\*"; DestDir: "{app}\frontend"; Excludes: ".env,node_modules,build,.cache"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "scripts\*.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "dynsoft.ico"; DestDir: "{app}"; Flags: ignoreversion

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
Filename: "{app}\post-install.bat"; Parameters: "{code:PortParam}"; BeforeInstall: WritePrefill; StatusMsg: "Construction et démarrage des conteneurs Docker (5 à 15 min la première fois)..."; Flags: runhidden waituntilterminated; Check: DockerAvailable
Filename: "{app}\ouvrir.bat"; Description: "Ouvrir {#AppName} dans le navigateur"; Flags: postinstall nowait skipifsilent; Check: DockerAvailable

[UninstallRun]
Filename: "{app}\desinstaller.bat"; Parameters: "{code:UninstallMode}"; Flags: runhidden waituntilterminated; RunOnceId: "StopContainers"

[Code]
{ Plus aucun paramètre sensible saisi ici ni écrit dans un fichier : le mot de passe PostgreSQL et la clé de chiffrement sont générés
  dans deploy\local\secrets par post-install.bat ; la pharmacie, le jeton cloud et les options sont saisis dans l'assistant web
  (http://localhost) au premier démarrage et enregistrés chiffrés en base. Une installation existante est détectée par la base. }
var
  PortPage: TInputQueryWizardPage;
  ShopPage: TInputQueryWizardPage;
  OptionsPage: TInputOptionWizardPage;
  HasDocker: Boolean;

function DockerAvailable: Boolean;
begin
  Result := HasDocker;
end;

function PortParam(Param: String): String;
begin
  if PortPage <> nil then Result := Trim(PortPage.Values[0]) else Result := '80';
  if Result = '' then Result := '80';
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

procedure InitializeWizard;
begin
  PortPage := CreateInputQueryPage(wpSelectDir, 'Accès réseau',
    'Port d''accès à l''application',
    'Laissez 80 pour ouvrir http://localhost (et http://ADRESSE_IP_DU_PC depuis les autres postes). ' +
    'Choisissez un autre port (ex. 8080) uniquement si le 80 est déjà utilisé.' + #13#10#13#10 +
    'Première installation : à la fin, le navigateur s''ouvre sur l''assistant qui demande l''identifiant de la pharmacie et le ' +
    'jeton de synchronisation (fournis par DynSoft), vérifie le jeton sur le cloud et importe la pharmacie.' + #13#10 +
    'Mise à jour : la base et la configuration existantes sont conservées, aucune question supplémentaire.');
  PortPage.Add('Port :', False);
  PortPage.Values[0] := '80';

  ShopPage := CreateInputQueryPage(PortPage.ID, 'Commerce à installer',
    'Pharmacie ou boutique reliée à ce serveur',
    'Valeurs fournies par DynSoft (plateforme cloud → commerce → jeton). Elles pré-remplissent l''assistant web, qui les vérifie ' +
    'sur le cloud avant l''import. Laissez vide pour les saisir dans le navigateur.');
  ShopPage.Add('Identifiant du commerce (CLOUD_SYNC_SLUG, ex. test) :', False);
  ShopPage.Add('Nom de la base (TENANT_SCHEMA, ex. t_test) :', False);
  ShopPage.Add('Jeton de synchronisation :', True);
  ShopPage.Add('Heure de remontée vers le cloud (0 à 23) :', False);
  ShopPage.Values[3] := '4';

  OptionsPage := CreateInputOptionPage(ShopPage.ID, 'Options du serveur', 'Réglages de démarrage et de sécurité',
    'Le fournisseur SMS (Orange) et ses identifiants sont fournis automatiquement par le cloud DynSoft.', False, False);
  OptionsPage.Add('Import automatique depuis le cloud au démarrage si la base locale est vide (CLOUD_IMPORT_ON_START)');
  OptionsPage.Add('Double authentification par SMS à la connexion (TWO_FACTOR_SMS)');
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := ((PageID = ShopPage.ID) or (PageID = OptionsPage.ID)) and DbExists;
end;

function BoolFlag(B: Boolean): String;
begin
  if B then Result := '1' else Result := '0';
end;

procedure WritePrefill;
var
  Dir, Content: String;
begin
  if DbExists or ((Trim(ShopPage.Values[0]) = '') and (Trim(ShopPage.Values[1]) = '') and (Trim(ShopPage.Values[2]) = '')) then exit;
  Dir := ExpandConstant('{app}\deploy\local\prefill');
  ForceDirectories(Dir);
  Content := 'CLOUD_SYNC_SLUG=' + Lowercase(Trim(ShopPage.Values[0])) + #13#10 +
             'TENANT_SCHEMA=' + Lowercase(Trim(ShopPage.Values[1])) + #13#10 +
             'CLOUD_SYNC_TOKEN=' + Trim(ShopPage.Values[2]) + #13#10 +
             'CLOUD_SYNC_HOUR=' + Trim(ShopPage.Values[3]) + #13#10 +
             'CLOUD_IMPORT_ON_START=' + BoolFlag(OptionsPage.Values[0]) + #13#10 +
             'TWO_FACTOR_SMS=' + BoolFlag(OptionsPage.Values[1]) + #13#10;
  SaveStringToFile(Dir + '\setup.env', Content, False);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Port: Integer;
begin
  Result := True;
  if CurPageID = PortPage.ID then begin
    Port := StrToIntDef(Trim(PortPage.Values[0]), 0);
    if (Port < 1) or (Port > 65535) then begin MsgBox('Port invalide.', mbError, MB_OK); Result := False; end;
  end;
  if CurPageID = ShopPage.ID then begin
    Port := StrToIntDef(Trim(ShopPage.Values[3]), -1);
    if (Port < 0) or (Port > 23) then begin MsgBox('Heure de remontée invalide (0 à 23).', mbError, MB_OK); Result := False; end
    else if (Trim(ShopPage.Values[0]) <> '') and (Trim(ShopPage.Values[1]) = '') then begin
      MsgBox('Saisissez aussi le nom de la base (TENANT_SCHEMA, ex. t_test).', mbError, MB_OK); Result := False; end;
  end;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  if DbExists then
    Result := 'Opération : MISE À JOUR (base de données et configuration conservées, pas de réimport)' + NewLine + NewLine
  else
    Result := 'Opération : PREMIÈRE INSTALLATION' + NewLine +
              Space + 'Commerce : ' + Trim(ShopPage.Values[0]) + '  ·  Base : ' + Trim(ShopPage.Values[1]) + '  ·  Remontée cloud : ' + Trim(ShopPage.Values[3]) + ' h' + NewLine +
              Space + 'Le commerce est vérifié et importé depuis le cloud dans l''assistant web (navigateur) à la fin.' + NewLine +
              Space + 'Le jeton est conservé dans un fichier protégé, supprimé automatiquement après l''installation.' + NewLine +
              Space + 'Port : ' + PortParam('') + NewLine + NewLine;
  Result := Result + MemoDirInfo;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Status: AnsiString;
begin
  if (CurStep = ssDone) and HasDocker then begin
    if LoadStringFromFile(ExpandConstant('{app}\import-status.txt'), Status) and (Trim(Status) <> '') then
      MsgBox(Trim(Status), mbInformation, MB_OK);
  end;
end;

function UninstallMode(Param: String): String;
begin
  if MsgBox('Supprimer aussi la base de données de la pharmacie (toutes les ventes, stocks, clients) ?' + #13#10#13#10 +
            'Oui = suppression définitive des données.' + #13#10 +
            'Non = les conteneurs sont arrêtés mais les données sont conservées pour une réinstallation.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    Result := 'purge'
  else
    Result := 'keep';
end;
