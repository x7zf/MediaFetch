; Inno Setup script. build.py compiles it and passes in the version number.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
; AppId identifies the app, so a newer setup updates the old installation. Never change it.
AppId={{8E2C6A54-3F1B-4C9D-9A7E-5B0D2F4C81A6}
AppName=YT Downloader
AppVersion={#AppVersion}
AppVerName=YT Downloader {#AppVersion}
; Installs for the current user only, so no administrator rights are needed.
PrivilegesRequired=lowest
DefaultDirName={autopf}\YT Downloader
DisableProgramGroupPage=yes
DisableDirPage=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist
OutputBaseFilename=YTDownloader-Setup
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\YTDownloader.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Add a desktop shortcut"; GroupDescription: "Shortcuts:"

[InstallDelete]
; Remove the old program files before an update, so nothing stale is left over.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\YTDownloader\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\YT Downloader"; Filename: "{app}\YTDownloader.exe"
Name: "{autodesktop}\YT Downloader"; Filename: "{app}\YTDownloader.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\YTDownloader.exe"; Description: "Start YT Downloader"; Flags: nowait postinstall skipifsilent
