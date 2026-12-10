# 部署手册

## 1. 规划

| 组件 | 部署位置 | 默认端口 | 说明 |
|------|----------|----------|------|
| 监控后台 + Web | 一台常开的主机/服务器（Windows 或 Linux） | TCP 8848 | 单进程，SQLite，无需数据库中间件 |
| 被控端 Agent | 每台需要监控的工作站 | 无入站端口 | 仅主动向后台发起 HTTP 上报 |
| 监控 Web | 浏览器访问后台地址 | — | Chrome / Edge 最新版 |
| 管理 Web | 浏览器访问 `/admin` | — | 仅管理员 |

最低配置：2 核 / 4 GB / 20 GB 可用磁盘；20 台主机、14 天样本约占用 300–500 MB。

## 2. 服务端

### 2.1 依赖

- Python 3.10+（3.11/3.12 均可）
- 无需 Node.js（前端已构建并由后台托管；二次开发除外）

### 2.2 启动

```powershell
cd server
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8848 --no-access-log
```

或直接双击 `server\run_server.bat`。

**安装包方式**：运行 `installer/Output/HostMonitor-Server-Setup-1.0.0-light.exe`，会自动完成：

- 安装 `hwm-server.exe` 到 `C:\Program Files\HostMonitorServer`；
- 创建「启动 Host Monitor 服务」开始菜单快捷方式，并默认创建桌面快捷方式；
- 默认勾选「开机自动启动」，写入当前用户 `HKCU\...\Run`，登录后自动启动托盘与服务；
- 安装完成后立即启动托盘程序（可在托盘打开监控/管理/API 文档、数据目录、日志，重启或退出）；
- 放行防火墙 TCP 8848（域/专用网络）；
- 数据与日志写入 `C:\ProgramData\HostMonitorServer\data`（`server.log` 5 MB × 3 轮转）。
- 支持直接覆盖安装：安装前会停止旧托盘/服务、删除旧计划任务，保留数据目录与管理员密码/API Key。

卸载时任务、防火墙规则与程序文件会移除，`ProgramData` 下的数据保留。

首次启动生成（安装版目录为 `C:\ProgramData\HostMonitorServer\data`，源码模式为 `server/data`）：

- `monitor.db`
- `admin-password.txt`（初始管理员密码）
- `agent-api-key.txt`（默认只读 API Key）

打开 `http://<服务器IP>:8848/admin`，用 `admin` + 初始密码登录，**立即在「系统设置 → 修改密码」中更换密码**。

### 2.3 防火墙

Windows（管理员 PowerShell）：

```powershell
New-NetFirewallRule -DisplayName "Host Monitor 8848" -Direction Inbound `
  -Protocol TCP -LocalPort 8848 -Action Allow -Profile Domain,Private
```

Linux：

```bash
sudo ufw allow from 192.168.0.0/16 to any port 8848 proto tcp
```

只对可信网段开放；不要把 8848 映射到公网。

### 2.4 开机自启

**方式一：安装包默认（当前用户登录后，托盘）**

安装时「开机自动启动」默认勾选，会写入：

```text
HKCU\Software\Microsoft\Windows\CurrentVersion\Run
  HostMonitorServer = "C:\Program Files\HostMonitorServer\hwm-server.exe" --tray
```

用户登录后自动显示托盘并启动服务。托盘菜单里的「开机自动启动」可随时切换；
该方式依赖桌面登录，适合有登录会话的工作站或机房管理机。

**方式二：无人登录常开（headless + 计划任务）**

如果服务器需要开机即运行、不依赖用户登录，先取消安装包的用户自启，再创建计划任务：

```powershell
schtasks /Create /TN "HostMonitorServer" /SC ONSTART /RU "SYSTEM" /RL HIGHEST /F `
  /TR "\"C:\Program Files\HostMonitorServer\hwm-server.exe\" --headless"
```

headless 模式不显示托盘，但使用同一套服务与数据目录（`%ProgramData%\HostMonitorServer\data`）。
如需自定义端口或数据目录，用一个批处理先 `set HWM_PORT=...` / `set HWM_DATA_DIR=...`，再把该批处理作为任务程序。

**方式三：NSSM / WinSW 注册为 Windows 服务**（适合长期运维），启动参数使用 `--headless`。

### 2.5 反向代理与 HTTPS（跨网段时）

Nginx 片段：

```nginx
server {
    listen 443 ssl;
    server_name monitor.example.internal;
    ssl_certificate     /etc/ssl/monitor.crt;
    ssl_certificate_key /etc/ssl/monitor.key;

    location / {
        proxy_pass http://127.0.0.1:8848;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";   # WebSocket
    }
}
```

被控端登记地址填 `https://monitor.example.internal` 即可。后台已信任 `X-Forwarded-For` 用于展示来源 IP。

### 2.6 数据备份与升级

- 备份：停止服务后复制 `server/data/monitor.db`（以及 `-wal`、`-shm`）；或使用 `sqlite3 monitor.db ".backup backup.db"` 在线备份。
- 升级：替换 `server/app` 与 `web/dist`，重启服务；数据库结构自动兼容（当前版本无破坏性迁移）。
- 重置演示/测试数据：停止服务，删除 `monitor.db*` 后重启，会重新生成管理员密码与 API Key。
- 清理历史：管理端调整保留天数；后台每小时自动清理过期样本，也可手工删除 `samples` 表历史。

## 3. 被控端

### 3.1 安装

运行 `HostMonitor-Agent-Setup-1.0.0-light.exe`：

- 默认安装到 `C:\Program Files\HostMonitor\`。
- 勾选「开机自动启动」（默认）。
- 安装完成后自动启动，首次弹出登记窗口。

登记窗口字段：

| 字段 | 必填 | 说明 |
|------|------|------|
| 服务端地址 | 是 | 如 `http://192.168.1.10:8848`，不要带斜杠 |
| 注册码 | 按服务端设置 | 管理端开启「要求注册码」时必填 |
| 显示名称 | 是 | 建议用资产编号，如 `RENDER-01` |
| 分组 / 负责人 / 备注 | 否 | 便于筛选与台账管理 |

点击「登记并启动」后：

1. 成功则写入配置并关闭窗口，托盘出现图标；
2. 若服务端关闭自动审批，状态为「待审批」，需管理员在 `/admin/approvals` 通过；
3. 令牌失效或换机时，管理端「重置令牌」后重新登记。

### 3.2 静默部署

```powershell
HostMonitor-Agent-Setup-1.0.0-light.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART `
  /SERVER=http://192.168.1.10:8848 /KEY=<注册码>
```

安装参数写入 `HKLM\Software\HostMonitor`，首次运行时预填。适合域策略或批处理批量下发。

> 静默安装（`/VERYSILENT`）不会立即启动程序（避免会话 0 无桌面），下次用户登录时由开机自启拉起；
> 也可手动运行 `"C:\Program Files\HostMonitor\hwm-agent.exe" --tray`。安装包未做代码签名，
> SmartScreen 可能提示「未知发布者」，企业环境可先做内部签名或加入白名单。

### 3.3 文件与注册表

| 项目 | 路径 |
|------|------|
| 程序 | `C:\Program Files\HostMonitor\hwm-agent.exe` |
| 配置 | `%ProgramData%\HostMonitor\agent.json` |
| 日志 | `%ProgramData%\HostMonitor\logs\agent.log`（1 MB × 3 轮转） |
| 开机自启 | `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` → `"…\hwm-agent.exe" --tray` |
| 安装参数 | `HKLM\Software\HostMonitor`（ServerUrl / EnrollmentKey） |

### 3.4 托盘菜单

- 状态：已连接 / 重连中，显示当前 CPU、GPU 占用。
- 打开监控总览、打开本机详情。
- 重新登记（换服务端或令牌失效时）。
- 查看日志。
- 开机自动启动（勾选切换）。
- 退出。

### 3.5 卸载

控制面板卸载，或：

```powershell
"C:\Program Files\HostMonitor\unins000.exe" /VERYSILENT
```

卸载会结束进程并移除开机自启；`%ProgramData%\HostMonitor` 下的配置与日志保留，便于排查，可手工删除。

### 3.6 命令行参数（调试）

```powershell
hwm-agent.exe --register              # 强制打开登记窗口
hwm-agent.exe --tray                  # 有配置时直接驻留托盘（开机自启用）
hwm-agent.exe --headless              # 无托盘运行，日志输出到文件
hwm-agent.exe --once                  # 采集一次并打印 JSON（诊断）
hwm-agent.exe --server http://ip:8848 # 预填服务端地址
hwm-agent.exe --version
```

## 4. 验收清单

- [ ] 服务器防火墙放行 8848，其他机器浏览器能打开 `/` 与 `/admin`。
- [ ] 管理端已修改初始密码；`admin-password.txt` 已删除。
- [ ] 至少一台被控端安装并登记成功，总览出现该主机，5 秒内数据刷新。
- [ ] 被控端重启后自动驻留托盘并恢复上报。
- [ ] 关闭被控端网络 1 分钟，总览显示离线；恢复后自动上线。
- [ ] 管理端「注册审批」「API 密钥」「审计日志」可正常操作。
- [ ] `tools/hwmctl.py idle` 返回候选主机与 GPU。
- [ ] 如启用注册码，错误注册码被拒绝；如关闭自动审批，新主机处于待审批。
- [ ] 备份 `monitor.db` 可用。

## 5. 故障排查

| 现象 | 排查 |
|------|------|
| 其他机器打不开 Web | 服务是否监听 `0.0.0.0`；防火墙入站规则；是否被安全软件拦截 |
| 登记提示「注册码不正确」 | 管理端核对注册码；注意首尾空格 |
| 登记提示「该主机已登记」 | 管理端对该主机「重置令牌」，再重新登记并审批 |
| 主机显示离线 | 被控端托盘是否「重连中」；服务端地址是否可达；系统时间是否偏差过大 |
| 显示「待审批」 | 管理端「注册审批」通过，或开启自动审批 |
| GPU 数据为空 | 是否 NVIDIA 显卡与驱动；`nvidia-smi` 是否可用；Agent 是否以受限用户运行 |
| CPU 温度 `—` | Windows 消费级平台通常不暴露 CPU 温度；可忽略或接入 LibreHardwareMonitor |
| 页面无数据/白屏 | 是否执行过 `pnpm build`；`web/dist` 是否存在；浏览器控制台报错 |
| WebSocket 一直「重连中」 | 反向代理是否转发 Upgrade 头；浏览器是否被代理拦截 |
| 数据库过大 | 调低保留天数；确认清理任务运行；必要时手工清理 `samples` |

日志位置：

- 服务端：控制台输出（或任务计划程序历史）；建议重定向到文件。
- 被控端：`%ProgramData%\HostMonitor\logs\agent.log`。
