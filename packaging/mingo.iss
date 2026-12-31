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

[InstallDelete]
; Piper, the voice engine of before (38 MB): an update does not remove by itself what is no longer in the package
Type: filesandordirs; Name: "{app}\_internal\bin\piper"

[Files]
Source: "..\dist\Mingo\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; a USB stick with the AI and the voices in "modelli" beside the installer: copied, so the new PC downloads nothing.
; Without that folder Mingo downloads them by itself, as always
Source: "{src}\modelli\*"; DestDir: "{localappdata}\Mingo\models"; ExternalSize: 5300000000; Check: ModelsBeside; Flags: external skipifsourcedoesntexist onlyifdoesntexist recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Mingo"; Filename: "{app}\Mingo.exe"
Name: "{autodesktop}\Mingo"; Filename: "{app}\Mingo.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Mingo.exe"; Description: "Avvia Mingo adesso"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{cmd}"; Parameters: "/C taskkill /IM Mingo.exe /F"; Flags: runhidden; RunOnceId: "StopMingo"

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\Mingo\models"
; the "Mingo" tab of Word (mingo/packages/documents/word_tab.py)
Type: files; Name: "{userappdata}\Microsoft\Word\STARTUP\Mingo.dotm"

[Code]
const
  WebView2Key = 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

function HasWebView2(Root: Integer): Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(Root, WebView2Key, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0');
end;

function ModelsBeside: Boolean;
begin
  Result := DirExists(ExpandConstant('{src}\modelli'));
end;

function WebView2Installed: Boolean;
begin
  Result := HasWebView2(HKCU) or HasWebView2(HKLM32) or HasWebView2(HKLM64);
end;

function OnDownloadProgress(const Url, FileName: String; const Progress, ProgressMax: Int64): Boolean;
begin
  Result := True;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
begin
  if (CurStep = ssPostInstall) and not WebView2Installed then
  begin
    WizardForm.StatusLabel.Caption := 'Installo un componente di Windows necessario (WebView2)...';
    try
      DownloadTemporaryFile('https://go.microsoft.com/fwlink/p/?LinkId=2124703', 'MicrosoftEdgeWebview2Setup.exe', '', @OnDownloadProgress);
      Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe'), '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    except
      Log('WebView2 download failed: ' + GetExceptionMessage);
    end;
  end;
end;
