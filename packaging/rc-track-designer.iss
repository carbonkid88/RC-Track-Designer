#define ReleaseVersion "0.5.0"

[Setup]
AppId=RC-Track-Designer
AppName=RC Track Designer
AppVersion={#ReleaseVersion}
AppPublisher=carbonKID
DefaultDirName={localappdata}\Programs\RC Track Designer
DefaultGroupName=RC Track Designer
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\artifacts
OutputBaseFilename=RC-Track-Designer_v{#ReleaseVersion}_Setup_win64
SetupIconFile=..\src\rc_track_designer\assets\rc_track_designer.ico
UninstallDisplayIcon={app}\RC-Track-Designer.exe
VersionInfoVersion={#ReleaseVersion}
VersionInfoProductVersion={#ReleaseVersion}
LicenseFile=..\LICENSE.txt
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Files]
Source: "..\dist\RC-Track-Designer_v{#ReleaseVersion}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\RC Track Designer"; Filename: "{app}\RC-Track-Designer.exe"
