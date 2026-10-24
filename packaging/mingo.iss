; Inno Setup script: per-user install, no admin rights needed (no UAC prompt).
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{5C1E7C2A-6E4B-4E9B-9C33-4D2B8F1A6A51}
AppName=Mingo
AppVersion={#AppVersion}
AppPublisher=Mingo
DefaultDirName={localappdata}\Programs\Mingo
DefaultGroupName=Mingo
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=MingoSetup
SetupIconFile=mingo.ico
UninstallDisplayIcon={app}\Mingo.exe
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

[Languages]
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "desktopicon"; Description: "Crea un'icona sul desktop"; GroupDescription: "Icone:"

[Files]
Source: "..\dist\Mingo\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Mingo"; Filename: "{app}\Mingo.exe"
Name: "{autodesktop}\Mingo"; Filename: "{app}\Mingo.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Mingo.exe"; Description: "Apri Mingo adesso"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\Mingo\models"
