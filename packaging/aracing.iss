#define MyAppName "ARacing"
#define MyAppVersion "0.6.0"
#define MyAppPublisher "ARacing Project"
#define MyAppURL "https://github.com/Alinyu330/aracing"
#define MyAppExeName "ARacing.exe"

[Setup]
AppId={{6F2A7D3E-9C4B-4E2A-A1F5-7B9E3C2D8A10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={localappdata}\ARacing
DefaultGroupName=ARacing
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=ARacing-{#MyAppVersion}-win64-setup
SetupIconFile=aracing.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}
VersionInfoVersion=0.6.0.0
VersionInfoDescription=ARacing 赛车游戏视觉自动驾驶
VersionInfoProductName=ARacing
VersionInfoProductVersion=0.6.0

[Languages]
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："; Flags: checkedonce

[Files]
Source: "..\dist\ARacing\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\ARacing 控制台"; Filename: "{app}\ARacing.exe"; Parameters: "gui"; WorkingDir: "{app}"; IconFilename: "{app}\ARacing.exe"
Name: "{group}\ARacing 命令行自动驾驶"; Filename: "{app}\start_autodrive.cmd"; WorkingDir: "{app}"; IconFilename: "{app}\ARacing.exe"
Name: "{group}\ARacing 设备自检"; Filename: "{app}\device_check.cmd"; WorkingDir: "{app}"; IconFilename: "{app}\ARacing.exe"
Name: "{group}\使用说明"; Filename: "{app}\README.md"
Name: "{group}\卸载 ARacing"; Filename: "{uninstallexe}"
Name: "{autodesktop}\ARacing"; Filename: "{app}\ARacing.exe"; Parameters: "gui"; WorkingDir: "{app}"; IconFilename: "{app}\ARacing.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\device_check.cmd"; Description: "运行设备自检"; Flags: postinstall nowait skipifsilent unchecked
Filename: "{app}\README.md"; Description: "打开使用说明"; Flags: postinstall shellexec skipifsilent unchecked

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  AppConfig, UserDir, BackupDir, UserConfig, Stamp: String;
begin
  if CurStep = ssInstall then
  begin
    AppConfig := ExpandConstant('{app}\config.yaml');
    UserDir := ExpandConstant('{%USERPROFILE}\.aracing');
    BackupDir := UserDir + '\backups';
    UserConfig := UserDir + '\config.yaml';
    if FileExists(AppConfig) then
    begin
      ForceDirectories(BackupDir);
      Stamp := GetDateTimeString('yyyymmdd_hhnnss', '-', ':');
      CopyFile(AppConfig, BackupDir + '\config_install_' + Stamp + '.yaml', False);
      if not FileExists(UserConfig) then
      begin
        ForceDirectories(UserDir);
        CopyFile(AppConfig, UserConfig, False);
      end;
    end;
  end;
  if (CurStep = ssPostInstall) and not WizardSilent then
    MsgBox('首次使用提示：' + #13#10 +
           '1) 虚拟 Xbox 手柄需安装 ViGEmBus；没有驱动可在 config.yaml 把 input.backend 改为 keyboard。' + #13#10 +
           '2) FH5 需开启 Data Out（端口 5300），并使用第三人称追车视角。' + #13#10 +
           '3) 在游戏地图上设置目的地，路面出现蓝色导航箭头后即可跟随。' + #13#10 +
           '4) 设置与历史版本在控制台“设置”页管理；更新/回退不会丢失用户设置。' + #13#10 +
           '5) 手机伴侣需 PC 与手机在同一 Wi-Fi，访问 http://<PC-IP>:8765/status。',
           mbInformation, MB_OK);
end;
