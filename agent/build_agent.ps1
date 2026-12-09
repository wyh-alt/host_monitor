<#
.SYNOPSIS
    构建主机监控 Windows 被控端单文件 exe。

.DESCRIPTION
    1. 生成 assets/hwm.ico（若不存在或强制重建）
    2. 调用 PyInstaller 按 hwm-agent.spec 打包（--onefile --windowed，已在 spec 内定义）
    3. 校验 dist/hwm-agent.exe 并输出体积

.PARAMETER Clean
    清理 build/ 与 dist/ 后全量重建。

.PARAMETER SkipIcon
    跳过图标生成（图标已存在时可用）。

.EXAMPLE
    pwsh -File agent\build_agent.ps1 -Clean
#>
[CmdletBinding()]
param(
    [switch]$Clean,
    [switch]$SkipIcon,
    [string]$Python = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $root
try {
    if (-not $Python) {
        $Python = (Get-Command python -ErrorAction Stop).Source
    }
    Write-Host "[1/4] Python: $Python"
    & $Python --version
    if ($LASTEXITCODE -ne 0) { throw "无法执行 Python" }

    Write-Host "[2/4] 生成图标 assets\hwm.ico"
    if ($SkipIcon -and (Test-Path (Join-Path $root "assets\hwm.ico"))) {
        Write-Host "      已存在，跳过"
    } else {
        & $Python (Join-Path $root "make_icon.py")
        if ($LASTEXITCODE -ne 0) { throw "生成图标失败" }
    }

    if ($Clean) {
        Write-Host "[3/4] 清理 build\ 与 dist\"
        Remove-Item -Recurse -Force (Join-Path $root "build") -ErrorAction SilentlyContinue
        Remove-Item -Recurse -Force (Join-Path $root "dist") -ErrorAction SilentlyContinue
    }

    Write-Host "[3/4] PyInstaller 打包"
    $pyArgs = @("-m", "PyInstaller", "--noconfirm", "--distpath", "dist", "--workpath", "build")
    if ($Clean) { $pyArgs += "--clean" }
    $pyArgs += "hwm-agent.spec"
    & $Python @pyArgs
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 打包失败" }

    $exe = Join-Path $root "dist\hwm-agent.exe"
    if (-not (Test-Path $exe)) { throw "未生成 $exe" }
    $item = Get-Item $exe
    Write-Host ("[4/4] 构建完成：{0}" -f $exe)
    Write-Host ("      体积：{0:N1} MB（{1:N0} 字节）" -f ($item.Length / 1MB), $item.Length)
    Write-Host ("      版本：{0}" -f $item.VersionInfo.FileVersion)
} finally {
    Pop-Location
}
