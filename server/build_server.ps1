$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "构建前端…"
Push-Location ..\web
pnpm build
Pop-Location

Write-Host "打包服务端…"
python -m PyInstaller --noconfirm --clean hwm-server.spec

Write-Host "产物：$PSScriptRoot\dist\hwm-server.exe"
