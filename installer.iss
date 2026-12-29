; Inno Setup script. build.py compiles it and passes in the version number.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
; AppId identifies the app, so a newer setup updates the old installation. Never change it.
AppId={{8E2C6A54-3F1B-4C9D-9A7E-5B0D2F4C81A6}
AppName=MediaFetch
AppVersion={#AppVersion}
AppVerName=MediaFetch {#AppVersion}
; Installs for the current user only, so no administrator rights are needed.
PrivilegesRequired=lowest
DefaultDirName={autopf}\MediaFetch
DisableProgramGroupPage=yes
DisableDirPage=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist
#ifdef Lite
; Same number as UPDATE_ASSET in src/app_update.py
OutputBaseFilename=MediaFetch-Update-r1
#else
OutputBaseFilename=MediaFetch-Setup
#endif
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\MediaFetch.exe
Compression=lzma2/ultra64
LZMAUseSeparateProcess=yes
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Add a desktop shortcut"; GroupDescription: "Shortcuts:"

#ifndef Lite
[InstallDelete]
; Remove the old program files before an update, so nothing stale is left over.
Type: filesandordirs; Name: "{app}\_internal"
#endif

Type: files; Name: "{app}\YTDownloader.exe"
Type: files; Name: "{autodesktop}\YT Downloader.lnk"
Type: files; Name: "{autoprograms}\YT Downloader.lnk"

[Files]
#ifdef Lite
; FFmpeg and Deno are already installed, so they are left out and kept.
Source: "dist\MediaFetch\*"; DestDir: "{app}"; Excludes: "\_internal\bin"; Flags: recursesubdirs createallsubdirs ignoreversion
#else
Source: "dist\MediaFetch\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
#endif
Source: "THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\MediaFetch"; Filename: "{app}\MediaFetch.exe"
Name: "{autodesktop}\MediaFetch"; Filename: "{app}\MediaFetch.exe"; Tasks: desktopicon

[Registry]
; The app adds this value for "Start when I sign in". Uninstalling removes it.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "MediaFetch"; ValueType: none; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\MediaFetch.exe"; Description: "Start MediaFetch"; Flags: nowait postinstall skipifsilent
; After a silent update, start the app again the way it was.
Filename: "{app}\MediaFetch.exe"; Parameters: "{code:RelaunchParams}"; Flags: nowait; Check: ShouldRelaunch

[Code]
// MediaFetch can be running in the tray. Ask it to quit before changing its files.
// Versions without this feature have no mutex, so they are never started here.
procedure QuitRunningApp;
var
  ResultCode, Tries: Integer;
begin
  if CheckForMutexes('MediaFetchRunning') then
    Exec(ExpandConstant('{app}\MediaFetch.exe'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Tries := 0;
  while CheckForMutexes('MediaFetchRunning') and (Tries < 60) do
  begin
    Sleep(250);
    Tries := Tries + 1;
  end;
end;

function ShouldRelaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:RELAUNCH|}') <> '');
end;

function RelaunchParams(Param: String): String;
begin
  if ExpandConstant('{param:RELAUNCH|}') = 'background' then
    Result := '--background'
  else
    Result := '';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  QuitRunningApp;
  Result := '';
#ifdef Lite
  if not FileExists(ExpandConstant('{app}\_internal\bin\ffmpeg.exe')) then
    Result := 'This is an update only. Please download MediaFetch-Setup.exe instead.';
#endif
end;

#ifdef Lite
// Remove the old program files, but keep FFmpeg and Deno.
procedure CurStepChanged(CurStep: TSetupStep);
var
  Found: TFindRec;
  Folder: String;
begin
  if CurStep <> ssInstall then
    exit;
  Folder := ExpandConstant('{app}\_internal\');
  if FindFirst(Folder + '*', Found) then
  try
    repeat
      if (Found.Name <> '.') and (Found.Name <> '..') and (CompareText(Found.Name, 'bin') <> 0) then
        if Found.Attributes and FILE_ATTRIBUTE_DIRECTORY <> 0 then
          DelTree(Folder + Found.Name, True, True, True)
        else
          DeleteFile(Folder + Found.Name);
    until not FindNext(Found);
  finally
    FindClose(Found);
  end;
end;
#endif

function InitializeUninstall: Boolean;
begin
  QuitRunningApp;
  Result := True;
end;
