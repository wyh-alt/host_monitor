# Host Monitor · 局域网主机硬件与算力监控

面向研发/渲染/仿真机房的轻量级主机监控平台：被控端一个安装包，登记后开机自启并驻留托盘；
Web 端集中展示所有主机的 CPU、GPU、内存、磁盘、网络、温度与进程；管理端负责审批、台账与策略；
同时提供只读 Agent API、命令行与 MCP 工具，让 AI Agent 能直接查询「哪台机器空闲」并把任务下发过去。

> 设计方案与同类开源方案对比见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。
> 视觉规范见 [docs/DESIGN.md](docs/DESIGN.md)，接口契约见 [docs/API.md](docs/API.md)。

## 功能

### 监控总览（默认页）
- 一屏 KPI：在线/繁忙/空闲/离线主机、待审批、平均 CPU/GPU、空闲 GPU、显存与内存占用；空闲状态默认带 30 分钟窗口（可配置），避免周期性高峰导致横跳。
- 整队负载趋势：多主机折线图，可切换 CPU / GPU / 内存 / 网络与 1h / 6h / 24h。
- GPU 资源板：按利用率升序排列，一眼看到可用的显卡与剩余显存；「闲置」按同一空闲窗口判定，避免周期任务导致横跳。
- 占用口径：GPU 资源板与主机清单均支持「窗口峰值 / 全局瞬时」切换，默认窗口峰值；窗口峰值取最近 30 分钟内的最大值，任何一次高峰都会让该主机在整个窗口内保持繁忙，避免均值被拉低后误判空闲。
- 主机清单：状态、CPU/GPU/内存进度条与迷你趋势、温度、运行时长、IP、最近上报；支持搜索、分组筛选、按负载排序。
- 运行事件：上线、离线、进入高负载、审批与登记记录。

### 单机详情
- CPU / 内存 / GPU / 磁盘四个仪表，CPU 各逻辑核心负载条。
- CPU 与内存、GPU 利用率与显存、网络吞吐、磁盘吞吐四张时序图，支持 1h / 6h / 24h / 7d。
- 内存占用构成环形图（按应用聚合 + 系统与缓存）。
- 进程列表（按 CPU/内存排序、可搜索）、显卡明细（显存/温度/功耗/风扇/占用进程）、硬件配置。

### 管理配置（独立入口 `/admin`，监控端不提供入口）
- 主机台账：编辑显示名、分组、负责人、备注、标签，启用/禁用、删除。
- 注册审批：新主机默认自动审批，也可切换为人工审批；支持批量通过。
- API 密钥：为脚本/AI Agent 创建只读密钥，可吊销。
- 系统设置：采集与落库间隔、离线判定、繁忙阈值、空闲窗口、注册码、Agent API 开关、数据保留天数。
- 审计日志：登录、审批、设置变更、密钥操作全记录。

### 服务端托盘与部署

- 服务端安装包创建「启动 Host Monitor 服务」开始菜单快捷方式和桌面快捷方式，默认勾选开机自启。
- 双击/登录后启动托盘程序：查看运行状态，打开监控总览、管理配置、API 文档、数据目录与日志，重启或退出服务。
- 无人值守服务器可用 `hwm-server.exe --headless` 注册计划任务或 Windows 服务，不显示托盘。

### 被控端
- Windows 单文件 exe + 安装包，安装后弹出登记窗口，填写服务端地址即可接入。
- 每 5 秒采集并上报：CPU（总/每核/频率/温度）、内存与交换、NVIDIA GPU（利用率/显存/温度/功耗/风扇/编解码/GPU 进程）、磁盘容量与吞吐、网络吞吐、进程 Top 40、系统运行时长。
- 驻留系统托盘，显示连接状态与实时负载；开机自启；单实例；日志轮转。
- 断网自动重连，令牌失效时提示重新登记。

### autorun 联动

- autorun 自动读取本机 Agent 配置（`%ProgramData%\HostMonitor\agent.json`），每 10 秒向服务端同步运行中程序的显存占用。
- GPU 资源板仅在主机**繁忙**时，于主机名后显示显存最高的程序标签，例如 `MSST API`；空闲主机不显示。名称末尾人为添加的 `(7862)` 端口会自动省略。
- 90 秒未更新自动隐藏标签；未安装 Agent 或 autorun 未运行时不影响监控。

### Agent 读取能力
- `GET /api/v1/fleet/idle`：按空闲评分返回候选主机与 GPU，候选主机需在空闲窗口内无高负载，附判定理由。
- `tools/hwmctl.py`：终端查询（`overview` / `hosts` / `idle` / `pick` / `host` / `series`）。
- `tools/hwm_mcp.py`：MCP stdio 服务，向 Claude / DSH / Cursor 等暴露 5 个工具。
- 详见 [docs/AGENT_API.md](docs/AGENT_API.md)，或访问独立字段文档 `http://<服务器IP>:8848/api-docs`。

## 截图

> 以下截图为 `tools/simulate_fleet.py` 演示数据下的界面。演示主机备注为「模拟数据源」，正式使用前执行 `python tools/reset_demo.py --yes --events` 清理。

| 总览 | 单机详情 |
|------|----------|
| ![总览](shots/overview.png) | ![详情](shots/detail.png) |

| 管理端 · 主机 | 管理端 · 设置 |
|---------------|----------------|
| ![管理端主机](shots/admin-hosts.png) | ![管理端设置](shots/admin-settings.png) |

| API 文档 | 管理端登录 |
|----------|------------|
| ![API 文档](shots/api-docs.png) | ![管理端登录](shots/admin-login.png) |

## API 文档

独立的字段级文档页：`http://<服务器IP>:8848/api-docs`（无需登录）。包含全部公开接口、请求/响应字段类型、
可空性、单位、枚举、错误码、HostSummary 等数据模型、curl/Python/CLI/MCP 示例与版本兼容策略。

在线页面对应的机器可读定义仍在 `/api/openapi.json`，交互式调试在 `/api/docs`。

## 架构

```
被控端 Agent（托盘，5s 上报） ──HTTP──► 监控后台 FastAPI + SQLite（0.0.0.0:8848）
                                            │
                        ┌───────────────────┼────────────────────┐
                        ▼                   ▼                    ▼
                   监控 Web /            管理 Web /admin       Agent API /api/v1
                   WebSocket 实时        审批 / 台账 / 策略     CLI / MCP
```

- 后端：Python 3.10+ / FastAPI / SQLite（WAL）。单进程，无外部中间件。
- 前端：React 18 + Vite + ECharts + Public Sans，浅色企业监控设计系统，无 UI 框架依赖。
- 采集：psutil + NVML（nvidia-ml-py）；Linux 额外支持传感器温度。
- 打包：PyInstaller + Inno Setup 6。

## 快速开始

### 1. 启动监控后台（任选一台常开机器）

**方式 A：安装包（推荐）**

运行 `installer/Output/HostMonitor-Server-Setup-1.0.0-light.exe`：安装到 `C:\Program Files\HostMonitorServer`，
创建「启动 Host Monitor 服务」开始菜单快捷方式与桌面快捷方式（默认勾选），并默认勾选「开机自动启动」。
安装完成后自动启动托盘程序，托盘内可打开监控总览、管理配置、API 文档、数据目录与日志，或重启/退出服务。
同时自动放行防火墙 8848。数据位于 `C:\ProgramData\HostMonitorServer\data`（首次启动生成管理员密码与 API Key）。支持覆盖安装：安装器会先停止旧托盘/服务与旧计划任务，保留数据目录。

**方式 B：源码运行**

```powershell
cd server
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8848 --no-access-log
```

首次启动会在 `server/data/` 生成：

| 文件 | 用途 |
|------|------|
| `admin-password.txt` | 管理员 `admin` 的初始密码（登录后请修改） |
| `agent-api-key.txt` | 默认只读 API Key（也可在管理端重建） |
| `monitor.db` | SQLite 数据库 |

浏览器打开：

- 监控端 `http://<服务器IP>:8848/`
- 管理端 `http://<服务器IP>:8848/admin`（监控端不提供入口，仅通过 URL 访问）
- API 文档 `http://<服务器IP>:8848/api-docs`

> 前端源码开发：`cd web && pnpm install && pnpm dev`（Vite 代理到 8848）。
> 构建后由 FastAPI 直接托管：`cd web && pnpm build`。

### 2. 安装被控端

1. 在内网任意一台被控机运行 `installer/Output/HostMonitor-Agent-Setup-1.0.0-light.exe`。
2. 首次运行弹出「主机监控 · 登记本机」：填写服务端地址（默认预填）、显示名称、分组、负责人，点击「登记并启动」。
3. 程序随后最小化到托盘，按服务端下发的间隔持续上报；开机自动启动。
4. 服务端开启「注册码」时，登记窗口需填写相同注册码；关闭「自动审批」时，新主机需在管理端审批后才会展示。

静默部署（域/批处理）：

```powershell
HostMonitor-Agent-Setup-1.0.0-light.exe /VERYSILENT /SUPPRESSMSGBOXES /SERVER=http://192.168.1.10:8848 /KEY=<注册码>
```

### 3. 查一台空闲 GPU 主机

```powershell
# 命令行
python tools/hwmctl.py idle --min-free-gpu-mb 8192 --max-gpu-util 15
python tools/hwmctl.py pick --min-free-gpu-mb 8192 --json

# 或直接调用 API
curl -H "X-Api-Key: hwm_xxx" "http://192.168.1.10:8848/api/v1/fleet/idle?min_free_gpu_mb=8192&max_gpu_util=15"
```

MCP 配置示例见 [docs/AGENT_API.md](docs/AGENT_API.md#6-mcp-接入)。

## 构建安装包

仓库只保留源码与构建脚本，不提交 exe / 安装包（单文件 18–34 MB）。在本机构建：

```powershell
# 被控端单文件 + Inno Setup 安装包
pwsh -File agent/build_agent.ps1
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer/agent.iss

# 服务端单文件 + 安装包（需先构建前端）
pwsh -File server/build_server.ps1
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer/server.iss
```

## 目录

```
server/        FastAPI 服务端（app/、data/）
agent/         被控端（hwm_agent/、build_agent.ps1）
web/           前端（dashboard + admin 两个入口）
installer/     安装包脚本与产物
tools/         hwmctl.py / hwm_mcp.py / simulate_fleet.py / smoke_test.py / shot.py
docs/          架构、设计、API、部署文档
shots/         界面截图
```

> 页面刷新节拍（WebSocket 每 3 秒推送）与 Agent 上报间隔（默认 5 秒）是两套时钟；页面底部会分别显示，重复快照属正常现象。

## 配置项

管理端「系统设置」可修改，落库即时生效（被控端在下一次心跳获取新的上报间隔）：

| 键 | 默认 | 说明 |
|----|------|------|
| `report_interval_sec` | 5 | 被控端上报间隔 |
| `sample_interval_sec` | 15 | 时序样本落库间隔 |
| `offline_after_sec` | 30 | 超过该时长未上报判定离线 |
| `retention_days` | 14 | 样本保留天数 |
| `auto_approve` | true | 新主机自动审批 |
| `require_enrollment_key` | false | 是否要求注册码 |
| `cpu_busy_threshold` | 70 | CPU 繁忙阈值（%） |
| `gpu_busy_threshold` | 60 | GPU 繁忙阈值（%） |
| `mem_busy_threshold` | 85 | 内存繁忙阈值（%） |
| `idle_window_min` | 30 | 连续多少分钟未达繁忙阈值才判为空闲 |
| `agent_api_enabled` | true | 是否开放只读 Agent API |

## 安全说明

- 平台按「可信局域网」设计，默认 HTTP、无 TLS。若需跨网访问，请在前置 Nginx/Caddy 上终止 TLS 并限制来源。
- 管理端使用 HttpOnly + SameSite=Lax 会话 Cookie，密码 scrypt 哈希；非 GET 请求校验 `X-Requested-With` 头。
- 被控端每台独立 32 字节令牌，服务端仅存 SHA-256；重置令牌后需重新登记并审批。
- Agent API Key 仅只读；请在管理端按需创建、定期轮换。
- 不要将 8848 端口直接暴露到公网。

## 已知限制

- 温度/风扇依赖硬件与驱动：Windows 上 NVIDIA GPU 由 NVML 提供；CPU 温度在多数消费级 Windows 上不可得（显示 `—`），Linux 走 psutil sensors。
- AMD/Intel 核显目前只上报型号与显存，不提供利用率；需要时可在被控端接入 LibreHardwareMonitor。
- 进程 CPU 百分比为 psutil 语义（可超过 100%，表示多核累计）。
- 被控端以当前用户身份运行，部分受保护进程无法读取名称/内存时会跳过。

## 开发与测试

```powershell
# 服务端端到端测试（注册、上报、总览、时序、Agent API、WebSocket、管理端）
python tools/smoke_test.py --password <管理员密码> --api-key <只读密钥>

# 管理流程回归（注册码、人工审批、令牌重置、禁用/启用）
python tools/test_flows.py --password <管理员密码>

# 灌入 8 台模拟主机 + 24 小时历史，便于前端联调与演示
python tools/simulate_fleet.py --password <管理员密码>

# 清理演示/测试数据（保留真实主机）
python tools/reset_demo.py --yes --events
```

完整验收记录见 [docs/TEST_REPORT.md](docs/TEST_REPORT.md)。

## 演示数据

当前工作区为便于查看完整界面保留了模拟主机；正式使用前请清理。若需要重新演示：

1. 启动服务端；
2. `python tools/simulate_fleet.py --password <管理员密码>`（前台运行，Ctrl+C 停止）；
3. 打开监控端即可看到 8 台不同负载画像的模拟主机与 24 小时趋势；
4. 结束演示后执行 `python tools/reset_demo.py --yes --events`。

模拟主机的备注为「模拟数据源」，管理端可单独删除，不影响真实主机。

版本：1.0.0
