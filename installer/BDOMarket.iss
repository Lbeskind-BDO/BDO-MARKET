#ifndef AppVer
  #define AppVer "1.0.0"
#endif
[Setup]
AppId={{B7D0A3F2-5C1E-4C55-9E0B-BD0A4E7A1001}
AppName=BDO 흑정령의 암시장
AppVersion={#AppVer}
AppPublisher=Lbeskind
DefaultDirName={localappdata}\Programs\BDOMarket
DefaultGroupName=BDO 흑정령의 암시장
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=BDOMarket-Setup-{#AppVer}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=yes
UninstallDisplayIcon={app}\BDOMarket.exe
DisableProgramGroupPage=yes
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Tasks]
Name: "desktopicon"; Description: "바탕화면 아이콘 만들기"; Flags: unchecked

[Files]
Source: "..\dist\BDOMarket\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "register_task.ps1"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\BDO 흑정령의 암시장"; Filename: "{app}\BDOMarket.exe"
Name: "{userdesktop}\BDO 흑정령의 암시장"; Filename: "{app}\BDOMarket.exe"; Tasks: desktopicon
Name: "{userstartup}\BDO 시세 수집"; Filename: "{app}\BDOMarket.exe"; Parameters: "--fetch"

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\register_task.ps1"" -Exe ""{app}\BDOMarket.exe"""; Flags: runhidden; StatusMsg: "자동 수집 작업 등록 중..."
Filename: "{app}\BDOMarket.exe"; Description: "프로그램 실행"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\register_task.ps1"" -Remove"; Flags: runhidden; RunOnceId: "RemoveTask"

[InstallDelete]
Type: files; Name: "{userstartup}\BDO 시세 수집.lnk"
