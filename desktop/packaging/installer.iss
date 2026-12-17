; Crystal Data Toolkit · Windows installer (Inno Setup 6)
#define MyAppName "晶体数据处理工具"
#define MyAppEnglish "Crystal Data Toolkit"
#ifndef MyAppVersion
  #error "Use packaging/build_windows.py to supply the build version and paths"
#endif
#ifndef MyFileVersion
  #error "Missing Windows file version"
#endif
#ifndef MySourceDir
  #error "Missing isolated source directory"
#endif
#ifndef MyOutputDir
  #error "Missing isolated output directory"
#endif
#define MyAppExeName "晶体数据处理工具.exe"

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
OutputDir={#MyOutputDir}
OutputBaseFilename=CrystalDataToolkit-v{#MyAppVersion}-windows-setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile={#MySourceDir}\LICENSE
VersionInfoCompany=qdTXTbp
VersionInfoDescription=Crystal Data Toolkit for Windows
VersionInfoProductName={#MyAppEnglish}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoTextVersion={#MyAppVersion}
VersionInfoVersion={#MyFileVersion}

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#MySourceDir}\*"; Excludes: "\工具数据,\工具数据\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Dirs]
Name: "{app}\工具数据"; Flags: uninsneveruninstall

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{userdesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
