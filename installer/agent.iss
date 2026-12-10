; ---------------------------------------------------------------------------
; 主机监控 · Windows 被控端安装包（Inno Setup 6）
;
; 构建：pwsh -File installer\build_agent.ps1
; 产物：installer\Output\HostMonitor-Agent-Setup-1.0.0.exe
;
; 静默部署示例：
;   HostMonitor-Agent-Setup-1.0.0.exe /SILENT /SERVER=http://192.168.1.10:8848 /KEY=abcd1234
; 安装参数写入 HKLM\Software\HostMonitor（ServerUrl / EnrollmentKey），
; Agent 首次运行读取并预填登记窗口；若已有登记信息则直接驻留托盘。
; ---------------------------------------------------------------------------

#define MyAppName "Host Monitor Agent"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Host Monitor"
#define MyAppExeName "hwm-agent.exe"
#define MyAppId "{{7C3F1D9A-2B54-4C8E-9E6A-5D1B8F0A3C72}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\HostMonitor
DefaultGroupName=主机监控
DisableProgramGroupPage=yes
AllowNoIcons=yes
OutputDir=Output
OutputBaseFilename=HostMonitor-Agent-Setup-1.0.0-light
SetupIconFile=..\agent\assets\hwm.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName=主机监控 Agent
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
CloseApplicationsFilter=*.exe
RestartApplications=no
UsePreviousAppDir=yes
UsePreviousTasks=yes
SetupLogging=yes
VersionInfoVersion=1.0.0.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription=主机监控被控端安装程序
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}

[Languages]
Name: "chinesesimplified"; MessagesFile: "..\agent\installer\ChineseSimplified.isl"

[Tasks]
Name: "autostart"; Description: "开机自动启动主机监控（推荐）"; GroupDescription: "启动选项："; Flags: checkedonce
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加图标："; Flags: unchecked

[Dirs]
; 让普通用户也能写配置与日志（安装时以管理员创建并授权）
Name: "{commonappdata}\HostMonitor"; Permissions: users-modify
Name: "{commonappdata}\HostMonitor\logs"; Permissions: users-modify

[Files]
Source: "..\agent\dist\hwm-agent.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\agent\assets\hwm.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\主机监控\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--tray"; IconFilename: "{app}\hwm.ico"; Comment: "主机监控被控端（驻留系统托盘）"
Name: "{autoprograms}\主机监控\卸载 主机监控"; Filename: "{uninstallexe}"
Name: "{autodesktop}\主机监控"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--tray"; IconFilename: "{app}\hwm.ico"; Tasks: desktopicon

[Registry]
; 开机自启（HKLM，所有用户；Agent 的托盘菜单会读写 HKCU，两者都识别）
Root: HKLM; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "HostMonitorAgent"; ValueData: """{app}\{#MyAppExeName}"" --tray"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#MyAppExeName}"; Parameters: "--tray"; Description: "立即启动主机监控"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; 先结束正在运行的 Agent，避免文件占用导致卸载残留
Filename: "{sys}\taskkill.exe"; Parameters: "/IM {#MyAppExeName} /F"; Flags: runhidden waituntilterminated; RunOnceId: "KillAgent"

[Code]
var
  BootstrapServer: String;
  BootstrapKey: String;

function GetParamAny(const Name1, Name2: String): String;
begin
  Result := ExpandConstant('{param:' + Name1 + '|}');
  if Result = '' then
    Result := ExpandConstant('{param:' + Name2 + '|}');
end;

procedure InitializeWizard();
begin
  { 读取静默部署参数：/SERVER= 与 /KEY=（大小写都接受） }
  BootstrapServer := GetParamAny('SERVER', 'server');
  BootstrapKey := GetParamAny('KEY', 'key');
end;

procedure WriteBootstrapRegistry();
begin
  if BootstrapServer <> '' then
  begin
    RegWriteStringValue(HKLM, 'Software\HostMonitor', 'ServerUrl', BootstrapServer);
    Log('已写入 ServerUrl=' + BootstrapServer);
  end;
  if BootstrapKey <> '' then
  begin
    RegWriteStringValue(HKLM, 'Software\HostMonitor', 'EnrollmentKey', BootstrapKey);
    Log('已写入 EnrollmentKey（长度 ' + IntToStr(Length(BootstrapKey)) + '）');
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    WriteBootstrapRegistry();
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ConfigPath: String;
  ConfigDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    { 清理安装时写入的引导参数，但保留 Agent 的本地登记配置 }
    RegDeleteValue(HKLM, 'Software\HostMonitor', 'ServerUrl');
    RegDeleteValue(HKLM, 'Software\HostMonitor', 'EnrollmentKey');
    { 该键下没有子键，值清空后直接删除空键 }
    RegDeleteKeyIfEmpty(HKLM, 'Software\HostMonitor');

    ConfigDir := ExpandConstant('{commonappdata}\HostMonitor');
    ConfigPath := ConfigDir + '\agent.json';
    if UninstallSilent then
      Exit;

    if FileExists(ConfigPath) then
      MsgBox('主机监控已卸载。' + #13#10 + #13#10 +
             '本机的登记信息与日志仍保留在：' + #13#10 + ConfigDir + #13#10 + #13#10 +
             '如需彻底清除，请手动删除该目录。', mbInformation, MB_OK)
    else
      MsgBox('主机监控已卸载。', mbInformation, MB_OK);
  end;
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
end;
