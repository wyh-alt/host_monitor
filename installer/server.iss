; Host Monitor Server 安装脚本（Inno Setup 6）
; 构建：ISCC.exe server.iss
; 依赖：..\server\dist\hwm-server.exe（由 server\build_server.ps1 生成）

#define MyAppName "Host Monitor Server"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Host Monitor"

[Setup]
AppId={{9C1D4B2E-6A31-4C77-9E2A-6F0B2C8D1E44}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\HostMonitorServer
DefaultGroupName=Host Monitor
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=HostMonitor-Server-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
UninstallDisplayIcon={app}\hwm-server.exe
SetupIconFile=..\agent\assets\hwm.ico
VersionInfoVersion={#MyAppVersion}

[Languages]
Name: "chinesesimplified"; MessagesFile: "..\agent\installer\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建监控台桌面快捷方式"; GroupDescription: "附加任务："; Flags: unchecked

[Files]
Source: "..\server\dist\hwm-server.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "server_install_task.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "打开监控总览.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "打开管理配置.bat"; DestDir: "{app}"; Flags: ignoreversion

[Dirs]
Name: "{commonappdata}\HostMonitorServer\data"; Permissions: users-modify

[Icons]
Name: "{group}\监控总览"; Filename: "{app}\打开监控总览.bat"; IconFilename: "{app}\hwm-server.exe"
Name: "{group}\管理配置"; Filename: "{app}\打开管理配置.bat"; IconFilename: "{app}\hwm-server.exe"
Name: "{group}\服务端数据目录"; Filename: "{commonappdata}\HostMonitorServer\data"
Name: "{group}\卸载 {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\监控总览"; Filename: "{app}\打开监控总览.bat"; IconFilename: "{app}\hwm-server.exe"; Tasks: desktopicon

[Run]
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""Host Monitor 8848"""; Flags: runhidden; StatusMsg: "清理旧防火墙规则…"
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""Host Monitor 8848"" dir=in action=allow protocol=TCP localport=8848 profile=domain,private"; Flags: runhidden; StatusMsg: "放行 TCP 8848…"
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\server_install_task.ps1"""; Flags: runhidden; StatusMsg: "注册开机自启任务并启动服务…"

[UninstallRun]
Filename: "schtasks"; Parameters: "/End /TN ""HostMonitorServer"""; Flags: runhidden; RunOnceId: "TaskEnd"
Filename: "schtasks"; Parameters: "/Delete /F /TN ""HostMonitorServer"""; Flags: runhidden; RunOnceId: "TaskDelete"
Filename: "taskkill"; Parameters: "/IM hwm-server.exe /F"; Flags: runhidden; RunOnceId: "KillServer"
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""Host Monitor 8848"""; Flags: runhidden; RunOnceId: "FwRemove"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  ErrorCode: Integer;
begin
  if (CurStep = ssPostInstall) and (not WizardSilent) then
    ShellExec('open', 'http://localhost:8848/admin', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
end;
