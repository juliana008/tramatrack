; Windows installer of TramaTrack (ADR 005). Build it with
; python scripts/build_installer.py, which passes the /D values below.
;
; It only installs and removes program files. The user's data folder
; (%LOCALAPPDATA%\TramaTrack, ADR 002) is never touched, so never add an
; [UninstallDelete] section.

#ifndef AppVersion
  #error Pass /DAppVersion=x.y.z
#endif
#ifndef AppFolder
  #error Pass /DAppFolder=<PyInstaller one-folder output>
#endif
#ifndef IconFile
  #error Pass /DIconFile=<application icon>
#endif
#ifndef OutputFolder
  #error Pass /DOutputFolder=<where to write the installer>
#endif

#define AppName "TramaTrack"
#define AppExe "TramaTrack.exe"
; The same id the application sets, so the taskbar groups it with the shortcut.
#define AppUserModelId "TramaTrack"

[Setup]
AppId={{6F1B7C0E-3C7D-4B8E-9C55-7A2D5E0B9F41}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Juliana
; Per user, without asking for an administrator.
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#AppName}
; A fixed folder can never be pointed at the data folder.
DisableDirPage=yes
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\{#AppExe}
OutputDir={#OutputFolder}
OutputBaseFilename=TramaTrack-{#AppVersion}-instalador
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Libraries of an earlier version, inside the program folder only.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#AppFolder}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AppUserModelId}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AppUserModelId}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
