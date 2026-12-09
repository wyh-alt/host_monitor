$ErrorActionPreference = "SilentlyContinue"
$exe = Join-Path $PSScriptRoot "hwm-server.exe"
schtasks /Create /F /TN "HostMonitorServer" /SC ONSTART /RU "SYSTEM" /RL HIGHEST /TR "`"$exe`""
schtasks /Run /TN "HostMonitorServer"
