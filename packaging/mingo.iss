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
CloseApplications=force
RestartApplications=no

[Languages]
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "autostart"; Description: "Avvia Mingo quando accendi il PC (consigliato: così lavora per te in background)"; GroupDescription: "Opzioni:"
Name: "desktopicon"; Description: "Crea un'icona sul desktop"; GroupDescription: "Opzioni:"; Flags: unchecked

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Mingo"; ValueData: """{app}\Mingo.exe"" --background"; Tasks: autostart; Flags: uninsdeletevalue

[Files]
Source: "..\dist\Mingo\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Mingo"; Filename: "{app}\Mingo.exe"
Name: "{autodesktop}\Mingo"; Filename: "{app}\Mingo.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Mingo.exe"; Description: "Avvia Mingo adesso"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{cmd}"; Parameters: "/C taskkill /IM Mingo.exe /F"; Flags: runhidden; RunOnceId: "StopMingo"

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\Mingo\models"
