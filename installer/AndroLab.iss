; AndroLab — Windows Installer (Inno Setup 6)
; Compile: ISCC.exe installer\AndroLab.iss

#define AppName "AndroLab"
#define AppVersion "1.0.0"
#define AppPublisher "Ahmad Asrizalmi"
#define AppExeName "AndroLab.exe"

[Setup]
AppId={{8E5C6B2F-3D91-4A0E-9C4B-ANDROLAB01}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\AndroLab
DefaultGroupName=AndroLab
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=output
OutputBaseFilename=AndroLab-Setup-{#AppVersion}
SetupIconFile=androlab.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "..\dist\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\server\*"; DestDir: "{app}\server"; Flags: recursesubdirs ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Jalankan {#AppName}"; Flags: nowait postinstall skipifsilent
