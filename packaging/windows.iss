; Inno Setup recipe for the Windows installer: iscc /DVersion=1.0.0 packaging\windows.iss
#ifndef Version
  #define Version "0.0.0"
#endif
[Setup]
AppId={{6E0B5C0E-6F0B-4C52-9E55-7B1F4B1D8A31}
AppName=PokeMMO Breeder
AppVersion={#Version}
AppPublisher=PokeMMO Breeder
; For this Windows user only, so it never asks for an administrator.
PrivilegesRequired=lowest
DefaultDirName={autopf}\PokeMMO Breeder
DisableProgramGroupPage=yes
DisableDirPage=yes
; One page with an Install button, as the instructions say.
DisableReadyPage=yes
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\Breeder.exe
OutputDir=..\dist
OutputBaseFilename=PokeMMO-Breeder-Windows
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
WizardImageFile=windows-side.bmp,windows-side-2x.bmp
WizardSmallImageFile=windows-corner.bmp,windows-corner-2x.bmp
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
[InstallDelete]
; Leftovers of the version being replaced. The player's list is in %APPDATA%, not here.
Type: filesandordirs; Name: "{app}\_internal"
[Files]
Source: "..\dist\PokeMMO Breeder\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Tasks]
Name: desktopicon; Description: "Put an icon on the desktop"
[Icons]
Name: "{autoprograms}\PokeMMO Breeder"; Filename: "{app}\Breeder.exe"
Name: "{autodesktop}\PokeMMO Breeder"; Filename: "{app}\Breeder.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\Breeder.exe"; Description: "Open PokeMMO Breeder"; Flags: nowait postinstall skipifsilent
; After an update the app started itself (app/update.py), it opens again.
Filename: "{app}\Breeder.exe"; Flags: nowait; Check: Reopen
[Messages]
WizardSelectTasks=Install PokeMMO Breeder
SelectTasksDesc=It takes a few seconds.
SelectTasksLabel2=Press Install to put PokeMMO Breeder on your computer.
[Code]
function Reopen: Boolean;
begin
  Result := ExpandConstant('{param:REOPEN|0}') = '1';
end;
// There's no page after the first one, so its button installs right away.
procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpSelectTasks then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall);
end;
