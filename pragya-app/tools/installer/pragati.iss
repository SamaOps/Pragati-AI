; Pragati AI installer (Inno Setup 6). Built by tools\build_windows.ps1 -Installer.
;
; USB layout for installing on pilot laptops (no internet needed):
;   PragatiSetup.exe
;   models\            <- copied from the dev machine (about 3.5 GB; skipped if missing)
;   pragya.config.json <- optional: school/pilot settings
;   MicrosoftEdgeWebView2RuntimeInstallerX64.exe  <- optional: offline WebView2, only for laptops without it
;
; Installs for the current Windows user (no admin password needed) into
; %LOCALAPPDATA%\Programs\Pragati. Student data stays in %LOCALAPPDATA%\Pragya and is kept on uninstall.

#define AppVer GetEnv("PRAGATI_VERSION")
#if AppVer == ""
  #define AppVer "0.0.0"
#endif

[Setup]
AppId={{6B0F2C7E-6A3B-4C55-9B7E-5D1A2F9C3E11}
AppName=Pragati AI
AppVersion={#AppVer}
AppPublisher=Sama
DefaultDirName={localappdata}\Programs\Pragati
DefaultGroupName=Pragati AI
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=PragatiSetup
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
UninstallDisplayIcon={app}\Pragati.exe
; About 4.5 GB with models: warn early instead of failing half way.
ExtraDiskSpaceRequired=4500000000

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "autostart"; Description: "Start Pragati when Windows starts (recommended for the pilot)"
Name: "desktopicon"; Description: "Desktop shortcut"

[Files]
; The app itself (built by PyInstaller). Models are NOT inside the setup file: they come from the USB.
Source: "..\..\dist\Pragati\*"; DestDir: "{app}"; Excludes: "\models\*,\pragya.config.json"; Flags: recursesubdirs ignoreversion
Source: "{src}\models\*"; DestDir: "{app}\models"; Excludes: "._*,.DS_Store,Thumbs.db"; Flags: external recursesubdirs skipifsourcedoesntexist ignoreversion
Source: "{src}\pragya.config.json"; DestDir: "{app}"; Flags: external skipifsourcedoesntexist ignoreversion

[Icons]
Name: "{group}\Pragati AI"; Filename: "{app}\Pragati.exe"
Name: "{group}\Pragati AI (lessons)"; Filename: "{app}\Pragati.exe"; Parameters: "--with-lessons"
Name: "{userdesktop}\Pragati AI"; Filename: "{app}\Pragati.exe"; Parameters: "--with-lessons"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "PragyaAI"; \
  ValueData: """{app}\Pragati.exe"""; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{src}\MicrosoftEdgeWebView2RuntimeInstallerX64.exe"; Parameters: "/silent /install"; \
  StatusMsg: "Installing Microsoft Edge WebView2 (needed for Pragati's window)..."; \
  Check: NeedWebView2 and WebView2InstallerOnUsb; Flags: waituntilterminated
Filename: "{app}\Pragati.exe"; Parameters: "--with-lessons"; Description: "Start Pragati now"; Flags: postinstall nowait skipifsilent
; An auto-update started by Pragati itself (/STARTAPP) opens Pragati again when it is done.
Filename: "{app}\Pragati.exe"; Flags: nowait; Check: StartAppAfterUpdate

[Code]
const
  WV2 = 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

function HasWebView2(): Boolean;
var v: String;
begin
  Result :=
    (RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\' + WV2, 'pv', v) and (v <> '') and (v <> '0.0.0.0')) or
    (RegQueryStringValue(HKLM, 'SOFTWARE\' + WV2, 'pv', v) and (v <> '') and (v <> '0.0.0.0')) or
    (RegQueryStringValue(HKCU, 'Software\' + WV2, 'pv', v) and (v <> '') and (v <> '0.0.0.0'));
end;

function StartAppAfterUpdate(): Boolean;
var i: Integer;
begin
  Result := False;
  for i := 1 to ParamCount do
    if CompareText(ParamStr(i), '/STARTAPP') = 0 then
      Result := True;
end;

function NeedWebView2(): Boolean;
begin
  Result := not HasWebView2();
end;

function WebView2InstallerOnUsb(): Boolean;
begin
  Result := FileExists(ExpandConstant('{src}\MicrosoftEdgeWebView2RuntimeInstallerX64.exe'));
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if WizardSilent() then
    Exit;
  if NeedWebView2() and not WebView2InstallerOnUsb() then
    Result := MsgBox('This laptop does not have Microsoft Edge WebView2, which Pragati needs to show its window.' + #13#10 +
      'Put MicrosoftEdgeWebView2RuntimeInstallerX64.exe next to PragatiSetup.exe, or install it first.' + #13#10#13#10 +
      'Continue anyway?', mbConfirmation, MB_YESNO) = IDYES;
  if Result and not DirExists(ExpandConstant('{src}\models')) and not DirExists(ExpandConstant('{localappdata}\Programs\Pragati\models')) then
    Result := MsgBox('No "models" folder next to the installer. Pragati will install, but without her voice, listening and AI.' + #13#10#13#10 +
      'Continue anyway?', mbConfirmation, MB_YESNO) = IDYES;
end;
