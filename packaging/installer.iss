; Installer di GhostALO per Windows (Inno Setup 6).
; Installa solo per l'utente corrente: non servono i permessi di amministratore.
#ifndef AppVersion
  #define AppVersion "0.5.0"
#endif

[Setup]
AppId={{6F3C2B1E-5A74-4C0D-9E2B-7A1D8C4F0B35}
AppName=GhostALO
AppVersion={#AppVersion}
AppPublisher=ALO (alox360-coder)
AppPublisherURL=https://github.com/alox360-coder
DefaultDirName={autopf}\GhostALO
DefaultGroupName=GhostALO
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\installer
OutputBaseFilename=GhostALO-Setup
SetupIconFile=ghostalo.ico
UninstallDisplayIcon={app}\GhostALO.exe
UninstallDisplayName=GhostALO
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\GhostALO\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\GhostALO"; Filename: "{app}\GhostALO.exe"
Name: "{autodesktop}\GhostALO"; Filename: "{app}\GhostALO.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\GhostALO.exe"; Description: "{cm:LaunchProgram,GhostALO}"; Flags: nowait postinstall skipifsilent
