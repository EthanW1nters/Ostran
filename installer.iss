[Setup]
AppName=Ostran
AppVersion=1.0.0
AppPublisher=Ostran Team
DefaultDirName={autopf}\Ostran
DefaultGroupName=Ostran
AllowNoIcons=yes
OutputDir=release
OutputBaseFilename=Ostran_Setup
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\Ostran\Ostran.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\Ostran\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Ostran"; Filename: "{app}\Ostran.exe"
Name: "{group}\{cm:UninstallProgram,Ostran}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Ostran"; Filename: "{app}\Ostran.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Ostran.exe"; Description: "{cm:LaunchProgram,Ostran}"; Flags: nowait postinstall skipifsilent
