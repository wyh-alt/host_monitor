<#
.SYNOPSIS
    构建 Windows 被控端安装包（Inno Setup 6）。

.DESCRIPTION
    1. 如 dist\hwm-agent.exe 不存在（或指定 -RebuildAgent），先调用 agent\build_agent.ps1
    2. 调用 ISCC 编译 installer\agent.iss
    3. 校验 installer\Output\HostMonitor-Agent-Setup-1.0.0.exe 并输出体积

.PARAMETER RebuildAgent
    强制重新打包 exe。

.PARAMETER Iscc
    ISCC.exe 路径，默认 Inno Setup 6 标准安装位置。

.EXAMPLE
    pwsh -File installer\build_agent.ps1
    pwsh -File installer\build_agent.ps1 -RebuildAgent
#>
[CmdletBinding()]
param(
    [switch]$RebuildAgent,
    [string]$Iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = Split-Path -Parent $root
$agentDir = Join-Path $repo "agent"
$agentExe = Join-Path $agentDir "dist\hwm-agent.exe"
$iss = Join-Path $root "agent.iss"
$output = Join-Path $root "Output\HostMonitor-Agent-Setup-1.0.0.exe"

if (-not (Test-Path $Iscc)) {
    throw "未找到 Inno Setup 编译器：$Iscc（请确认已安装 Inno Setup 6）"
}
if (-not (Test-Path $iss)) {
    throw "未找到安装脚本：$iss"
}

Write-Host "[1/3] 检查被控端 exe"
if ($RebuildAgent -or -not (Test-Path $agentExe)) {
    Write-Host "      调用 agent\build_agent.ps1 重新打包"
    & (Join-Path $agentDir "build_agent.ps1")
    if ($LASTEXITCODE -ne 0) { throw "构建 hwm-agent.exe 失败" }
} else {
    $item = Get-Item $agentExe
    Write-Host ("      使用现有：{0}（{1:N1} MB）" -f $agentExe, ($item.Length / 1MB))
}

if (-not (Test-Path $agentExe)) { throw "缺少 $agentExe" }

Write-Host "[2/3] 调用 Inno Setup 编译安装包"
& $Iscc $iss
if ($LASTEXITCODE -ne 0) { throw "ISCC 编译失败（退出码 $LASTEXITCODE）" }

Write-Host "[3/3] 校验产物"
if (-not (Test-Path $output)) { throw "未生成 $output" }
$setup = Get-Item $output
Write-Host ("      安装包：{0}" -f $setup.FullName)
Write-Host ("      体积：{0:N1} MB（{1:N0} 字节）" -f ($setup.Length / 1MB), $setup.Length)
