; Crystal Data Toolkit · Windows installer (Inno Setup 6)
#define MyAppName "晶体数据处理工具"
#define MyAppEnglish "Crystal Data Toolkit"
#define MyAppVersion "4.1"
#define MyAppExeName "晶体数据处理工具.exe"
#define MySourceDir "..\..\_desktop_build\release-v4.1\CrystalDataToolkit"

[Setup]
AppId={{3F5E2B2A-5D5B-49A6-8AE0-7D1C2B93C4A7}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion} · {#MyAppEnglish}
AppPublisher=qdTXTbp
AppPublisherURL=https://github.com/qdTXTbp/crystal-data-toolkit
AppSupportURL=https://github.com/qdTXTbp/crystal-data-toolkit/issues
AppUpdatesURL=https://github.com/qdTXTbp/crystal-data-toolkit/releases
DefaultDirName={localappdata}\Programs\CrystalDataToolkit
DefaultGroupName={#MyAppEnglish}
DisableProgramGroupPage=yes
AllowNoIcons=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\_desktop_build\release-v4.1
OutputBaseFilename=CrystalDataToolkit-v{#MyAppVersion}-windows-setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\..\_desktop_build\release-v4.1\CrystalDataToolkit\LICENSE
VersionInfoCompany=qdTXTbp
VersionInfoDescription=Crystal Data Toolkit for Windows
VersionInfoProductName={#MyAppEnglish}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoTextVersion={#MyAppVersion}
VersionInfoVersion=4.1.0.0

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#MySourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Dirs]
Name: "{app}\工具数据"

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{userdesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
