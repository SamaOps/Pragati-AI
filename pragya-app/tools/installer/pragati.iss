; Sama Didi installer (Inno Setup 6). Built by tools\build_windows.ps1 -Installer.
;
; USB layout for installing on pilot laptops (no internet needed):
;   ComputerDidiSetup.exe
;   models\            <- copied from the dev machine (about 3.5 GB; skipped if missing)
;   pragya.config.json <- optional: school/pilot settings
;   MicrosoftEdgeWebView2RuntimeInstallerX64.exe  <- optional: offline WebView2, only for laptops without it
;
; Installs for the current Windows user (no admin password needed) into
; %LOCALAPPDATA%\Programs\Pragati. Student data stays in %LOCALAPPDATA%\Pragya and is kept on uninstall.
; Only the names people see say "Sama Didi". AppId, the install folder, Pragati.exe and the data folder must
; never change: an update has to land on top of the installed app and keep every child's progress.

; Her name, as in ui/js/brand.js (tests check it). When it changes, add the old name to [InstallDelete].
#define DidiName "Sama Didi"

#define AppVer GetEnv("PRAGATI_VERSION")
#if AppVer == ""
  #define AppVer "0.0.0"
#endif
; A patch installer (small auto-update) holds only the files changed since PRAGATI_PATCH_BASE, taken from
; PRAGATI_APP_SRC (see tools/release_files.py). It refuses to run on any other installed version, or when a file it
; counts on (PRAGATI_PATCH_FILES: "size|path" lines) is missing or different: that laptop then takes the full installer.
#define AppSrc GetEnv("PRAGATI_APP_SRC")
#if AppSrc == ""
  #define AppSrc "..\..\dist\Pragati"
#endif
#define PatchBase GetEnv("PRAGATI_PATCH_BASE")
#define PatchFiles GetEnv("PRAGATI_PATCH_FILES")
#define OutName GetEnv("PRAGATI_SETUP_NAME")
#if OutName == ""
  #define OutName "ComputerDidiSetup"
#endif

[Setup]
AppId={{6B0F2C7E-6A3B-4C55-9B7E-5D1A2F9C3E11}
AppName={#DidiName}
AppVersion={#AppVer}
AppPublisher=Sama
DefaultDirName={localappdata}\Programs\Pragati
DefaultGroupName={#DidiName}
; Not the "Pragati AI" Start-menu folder an older install used (removed in [InstallDelete]).
UsePreviousGroup=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename={#OutName}
; Strongest compression: a smaller download for every laptop (it only makes the build slower).
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes
WizardStyle=modern
SetupIconFile=computer_didi.ico
UninstallDisplayIcon={app}\Pragati.exe
; Free disk space for the models is checked in InitializeSetup, only when the models come with it (a pendrive
; install). A silent auto-update brings no models: asking it for 4.5 GB made updates fail on full laptops.

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "autostart"; Description: "Start {#DidiName} automatically when Windows starts (optional — students can open from Desktop anytime)"; Flags: unchecked
Name: "desktopicon"; Description: "Desktop shortcut"

[Files]
#if PatchFiles != ""
Source: "{#PatchFiles}"; Flags: dontcopy
#endif
; The app itself (built by PyInstaller). Models are NOT inside the setup file: they come from the USB.
Source: "{#AppSrc}\*"; DestDir: "{app}"; Excludes: "\models\*,\pragya.config.json"; Flags: recursesubdirs ignoreversion
Source: "{src}\models\*"; DestDir: "{app}\models"; Excludes: "._*,.DS_Store,Thumbs.db"; Flags: external recursesubdirs skipifsourcedoesntexist ignoreversion
Source: "{src}\pragya.config.json"; DestDir: "{app}"; Flags: external skipifsourcedoesntexist ignoreversion

[Icons]
Name: "{group}\{#DidiName}"; Filename: "{app}\Pragati.exe"
Name: "{group}\{#DidiName} (lessons)"; Filename: "{app}\Pragati.exe"; Parameters: "--with-lessons"
Name: "{userdesktop}\{#DidiName}"; Filename: "{app}\Pragati.exe"; Tasks: desktopicon

[InstallDelete]
; Shortcuts from installs before 0.1.17 were called "Pragati AI": remove them so there are no doubles.
Type: files; Name: "{userdesktop}\Pragati AI.lnk"
Type: filesandordirs; Name: "{userprograms}\Pragati AI"
; Up to 0.1.19 they were called "Computer Didi".
Type: files; Name: "{userdesktop}\Computer Didi.lnk"
Type: filesandordirs; Name: "{userprograms}\Computer Didi"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "PragyaAI"; \
  ValueData: """{app}\Pragati.exe"" --startup"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{src}\MicrosoftEdgeWebView2RuntimeInstallerX64.exe"; Parameters: "/silent /install"; \
  StatusMsg: "Installing Microsoft Edge WebView2 (needed for {#DidiName}'s window)..."; \
  Check: NeedWebView2 and WebView2InstallerOnUsb; Flags: waituntilterminated
Filename: "{app}\Pragati.exe"; Description: "Start {#DidiName} now"; Flags: postinstall nowait skipifsilent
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

function InstalledVersion(): String;
begin
  Result := '';
  RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6B0F2C7E-6A3B-4C55-9B7E-5D1A2F9C3E11}_is1',
    'DisplayVersion', Result);
end;

#if PatchFiles != ""
function InstalledDir(): String;
begin
  Result := '';
  RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6B0F2C7E-6A3B-4C55-9B7E-5D1A2F9C3E11}_is1',
    'InstallLocation', Result);
  if Result = '' then
    Result := ExpandConstant('{localappdata}\Programs\Pragati');
  Result := AddBackslash(Result);
end;

// Are all the files this patch does not bring already here, with the right size?
function BaseFilesOk(): Boolean;
var Lines: TArrayOfString; i, p, Size: Integer; Name, Dir: String;
begin
  Result := False;
  ExtractTemporaryFile('base.txt');
  if not LoadStringsFromFile(ExpandConstant('{tmp}\base.txt'), Lines) then
    Exit;
  Dir := InstalledDir();
  for i := 0 to GetArrayLength(Lines) - 1 do begin
    p := Pos('|', Lines[i]);
    if p = 0 then
      Continue;
    Name := Copy(Lines[i], p + 1, Length(Lines[i]));
    StringChangeEx(Name, '/', '\', True);
    if not FileSize(Dir + Name, Size) or (Size <> StrToIntDef(Copy(Lines[i], 1, p - 1), -1)) then begin
      Log('Patch refused: missing or different file ' + Name);
      Exit;
    end;
  end;
  Result := True;
end;
#endif

function InitializeSetup(): Boolean;
var FreeBytes, TotalBytes: Int64; Code: Integer;
begin
  Result := True;
  if '{#PatchBase}' <> '' then begin
    // A patch only fits the version it was made from: anything else needs the full installer.
    Result := InstalledVersion() = '{#PatchBase}';
    if not Result then
      Log('Patch for {#PatchBase} refused: installed version is ' + InstalledVersion());
#if PatchFiles != ""
    if Result then
      Result := BaseFilesOk();
    // Refused at app start: open Didi again. After 2 tries it downloads the full installer instead.
    if not Result and StartAppAfterUpdate() then begin
      Sleep(3000);
      Exec(InstalledDir() + 'Pragati.exe', '', '', SW_SHOWNORMAL, ewNoWait, Code);
    end;
#endif
    Exit;
  end;
  if WizardSilent() then
    Exit;
  if NeedWebView2() and not WebView2InstallerOnUsb() then
    Result := MsgBox('This laptop does not have Microsoft Edge WebView2, which {#DidiName} needs to show its window.' + #13#10 +
      'Put MicrosoftEdgeWebView2RuntimeInstallerX64.exe next to ComputerDidiSetup.exe, or install it first.' + #13#10#13#10 +
      'Continue anyway?', mbConfirmation, MB_YESNO) = IDYES;
  if Result and DirExists(ExpandConstant('{src}\models')) and GetSpaceOnDisk64(ExpandConstant('{localappdata}'), FreeBytes, TotalBytes)
     and (FreeBytes < 6000000000) then
    Result := MsgBox('This laptop has less than 6 GB free. {#DidiName} and its models need about 6 GB.' + #13#10 +
      'Delete some files (or empty the Recycle Bin) first, or the copy may stop half way.' + #13#10#13#10 +
      'Continue anyway?', mbConfirmation, MB_YESNO) = IDYES;
  // Without pragya.config.json the laptop works offline but never sends anything to the dashboard.
  if Result and not FileExists(ExpandConstant('{src}\pragya.config.json'))
     and not FileExists(ExpandConstant('{localappdata}\Programs\Pragati\pragya.config.json')) then
    Result := MsgBox('No "pragya.config.json" next to the installer. {#DidiName} will work, but this laptop will NOT send' + #13#10 +
      'children''s progress to the dashboard until that file is added.' + #13#10#13#10 +
      'Put pragya.config.json next to ComputerDidiSetup.exe and run it again. Continue anyway?', mbConfirmation, MB_YESNO) = IDYES;
  if Result and not DirExists(ExpandConstant('{src}\models')) and not DirExists(ExpandConstant('{localappdata}\Programs\Pragati\models')) then
    Result := MsgBox('No "models" folder next to the installer. {#DidiName} will install, but without her voice, listening and AI.' + #13#10#13#10 +
      'Continue anyway?', mbConfirmation, MB_YESNO) = IDYES;
end;
