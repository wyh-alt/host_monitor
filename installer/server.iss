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
SetupIconFile=..\server\assets\server.ico
VersionInfoVersion={#MyAppVersion}

[Languages]
Name: "chinesesimplified"; MessagesFile: "..\agent\installer\ChineseSimplified.isl"

[Tasks]
Name: "autostart"; Description: "开机自动启动 Host Monitor 服务（推荐）"; GroupDescription: "启动选项："; Flags: checkedonce
Name: "desktopicon"; Description: "创建服务端桌面快捷方式"; GroupDescription: "附加任务："; Flags: checkedonce

[Files]
Source: "..\server\dist\hwm-server.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "打开监控总览.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "打开管理配置.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "打开API文档.bat"; DestDir: "{app}"; Flags: ignoreversion

[Dirs]
Name: "{commonappdata}\HostMonitorServer\data"; Permissions: users-modify

[Icons]
Name: "{group}\启动 Host Monitor 服务"; Filename: "{app}\hwm-server.exe"; Parameters: "--tray"; WorkingDir: "{app}"; IconFilename: "{app}\hwm-server.exe"; Comment: "在系统托盘启动服务端"
Name: "{group}\监控总览"; Filename: "{app}\打开监控总览.bat"; IconFilename: "{app}\hwm-server.exe"
Name: "{group}\管理配置"; Filename: "{app}\打开管理配置.bat"; IconFilename: "{app}\hwm-server.exe"
Name: "{group}\API 文档"; Filename: "{app}\打开API文档.bat"; IconFilename: "{app}\hwm-server.exe"
Name: "{group}\服务端数据目录"; Filename: "{commonappdata}\HostMonitorServer\data"
Name: "{group}\卸载 {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Host Monitor 服务端"; Filename: "{app}\hwm-server.exe"; Parameters: "--tray"; WorkingDir: "{app}"; IconFilename: "{app}\hwm-server.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "HostMonitorServer"; ValueData: """{app}\hwm-server.exe"" --tray"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "cmd.exe"; Parameters: "/c schtasks /End /TN ""HostMonitorServer"" >nul 2>&1"; Flags: runhidden; StatusMsg: "停止旧版计划任务…"
Filename: "cmd.exe"; Parameters: "/c schtasks /Delete /F /TN ""HostMonitorServer"" >nul 2>&1"; Flags: runhidden
Filename: "cmd.exe"; Parameters: "/c taskkill /IM hwm-server.exe /F >nul 2>&1"; Flags: runhidden; StatusMsg: "关闭旧版服务进程…"
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""Host Monitor 8848"""; Flags: runhidden
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""Host Monitor 8848"" dir=in action=allow protocol=TCP localport=8848 profile=domain,private"; Flags: runhidden; StatusMsg: "放行 TCP 8848…"
Filename: "{app}\hwm-server.exe"; Parameters: "--tray"; Description: "立即启动 Host Monitor 服务"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
Filename: "taskkill"; Parameters: "/IM hwm-server.exe /F"; Flags: runhidden; RunOnceId: "KillServer"
Filename: "schtasks"; Parameters: "/Delete /F /TN ""HostMonitorServer"""; Flags: runhidden; RunOnceId: "TaskDelete"
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""Host Monitor 8848"""; Flags: runhidden; RunOnceId: "FwRemove"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  ErrorCode: Integer;
begin
  if (CurStep = ssPostInstall) and (not WizardSilent) then
  begin
    Sleep(1800);
    ShellExec('open', 'http://localhost:8848/admin', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
  end;
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
end;
