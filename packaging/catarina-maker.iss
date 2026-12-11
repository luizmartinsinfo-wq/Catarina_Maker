[Setup]
AppId=CatarinaMaker
AppName=Catarina Maker
AppVersion=1.0.2
DefaultDirName=C:\Catarina Maker
DefaultGroupName=Catarina Maker
DisableProgramGroupPage=yes
OutputDir=..\installer
OutputBaseFilename=CatarinaMaker_Setup_1.0.2
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\CatarinaMaker.exe

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Files]
Source: "..\dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na area de trabalho"

[Icons]
Name: "{group}\Catarina Maker"; Filename: "{app}\CatarinaMaker.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Catarina Maker"; Filename: "{app}\CatarinaMaker.exe"; WorkingDir: "{app}"; Tasks: desktopicon
