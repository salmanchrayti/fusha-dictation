; Inno Setup 6 Script for Fusha Dictation (Lite & Offline)
; Build with: iscc /DEdition=Lite build\installer.iss
;         or: iscc /DEdition=Offline build\installer.iss

#ifndef Edition
  #define Edition "Lite"
#endif

#define MyAppName "Fusha Dictation"
#define MyAppNameAr "صوت الفصحى"
#define MyAppVersion "1.1.0"
#define MyAppPublisher "Salman Chrayti (سلمان شرايطي)"
#define MyAppURL "https://github.com/SalmanChrayti/fusha-dictation"
#define MyAppExeName "FushaDictation.exe"
#define SourceDir "..\dist\FushaDictation-" + Edition

#if Edition == "Offline"
  #define MyAppId "{{A8F6E210-1B4D-4F90-9A11-F05A00000002}"
  #define MyDisplayName "Fusha Dictation Offline — صوت الفصحى"
#else
  #define MyAppId "{{A8F6E210-1B4D-4F90-9A11-F05A00000001}"
  #define MyDisplayName "Fusha Dictation Lite — صوت الفصحى"
#endif

[Setup]
AppId={#MyAppId}
AppName={#MyDisplayName}
AppVersion={#MyAppVersion}
AppVerName={#MyDisplayName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={localappdata}\Programs\FushaDictation-{#Edition}
DefaultGroupName={#MyDisplayName}
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=FushaDictation-{#Edition}-Setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyDisplayName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
VersionInfoVersion=1.1.0.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyDisplayName} Installer

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a Desktop shortcut (إنشاء اختصار على سطح المكتب)"; GroupDescription: "Additional icons:"; Flags: checkedonce
Name: "autostart"; Description: "Start automatically with Windows (بدء التشغيل مع Windows)"; GroupDescription: "Startup:"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyDisplayName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\_internal\assets\icon.ico"; IconIndex: 0
Name: "{group}\Uninstall {#MyDisplayName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyDisplayName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\_internal\assets\icon.ico"; IconIndex: 0; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "FushaDictation"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: autostart

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyDisplayName}"; Flags: nowait postinstall skipifsilent
