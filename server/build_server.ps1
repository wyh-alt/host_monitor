$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "生成浅色图标…"
python ..\agent\make_icon.py
Copy-Item ..\agent\assets\hwm.ico assets\server.ico -Force

Write-Host "构建前端…"
Push-Location ..\web
pnpm build
Pop-Location

Write-Host "打包服务端…"
python -m PyInstaller --noconfirm --clean hwm-server.spec

Write-Host "产物：$PSScriptRoot\dist\hwm-server.exe"
