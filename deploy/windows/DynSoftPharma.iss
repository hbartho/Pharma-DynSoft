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
Source: "{#RepoRoot}\deploy\local\*"; DestDir: "{app}\deploy\local"; Excludes: ".env,backups\*,secrets\*,*.pdf"; Flags: ignoreversion recursesubdirs createallsubdirs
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
Filename: "{app}\post-install.bat"; Parameters: "{code:PortParam}"; StatusMsg: "Construction et démarrage des conteneurs Docker (5 à 15 min la première fois)..."; Flags: runhidden waituntilterminated; Check: DockerAvailable
Filename: "{app}\ouvrir.bat"; Description: "Ouvrir {#AppName} dans le navigateur"; Flags: postinstall nowait skipifsilent; Check: DockerAvailable

[UninstallRun]
Filename: "{app}\desinstaller.bat"; Parameters: "{code:UninstallMode}"; Flags: runhidden waituntilterminated; RunOnceId: "StopContainers"

[Code]
{ Plus aucun paramètre sensible saisi ici ni écrit dans un fichier : le mot de passe PostgreSQL et la clé de chiffrement sont générés
  dans deploy\local\secrets par post-install.bat ; la pharmacie, le jeton cloud et les options sont saisis dans l'assistant web
  (http://localhost) au premier démarrage et enregistrés chiffrés en base. Une installation existante est détectée par la base. }
var
  PortPage: TInputQueryWizardPage;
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
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  if DbExists then
    Result := 'Opération : MISE À JOUR (base de données et configuration conservées, pas de réimport)' + NewLine + NewLine
  else
    Result := 'Opération : PREMIÈRE INSTALLATION' + NewLine +
              Space + 'La pharmacie sera choisie et importée depuis le cloud dans l''assistant web (navigateur) à la fin.' + NewLine +
              Space + 'Aucun secret n''est écrit dans un fichier de configuration.' + NewLine +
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
