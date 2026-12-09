# 硬件监控平台 · 架构说明

## 1. 定位

面向局域网内多台 Windows / Linux 工作站的轻量级硬件与算力监控平台，解决三个问题：

1. **一眼看清整队主机的负载**：谁在跑大型渲染/训练任务，谁空闲。
2. **快速定位空闲 GPU**：给调度人员或 AI Agent 提供可编程的空闲资源查询。
3. **简单部署**：被控端一个安装包，登记即接入，开机自启并驻留托盘。

## 2. 技术选型结论（先调研后开发）

| 候选 | 结论 | 原因 |
|------|------|------|
| [Glances](https://github.com/nicolargo/glances)（LGPL-3.0） | 部分借鉴，不直接集成 | 单机采集能力完整（CPU/内存/磁盘/网络/传感器/GPU/进程，含 MCP），但为「单机」模型：无主机登记、审批、分组、跨机汇总视图、空闲 GPU 排序，Windows 端需 pip 安装且常驻方式不适合普通用户。 |
| [Netdata](https://github.com/netdata/netdata)（GPL-3.0） | 不采用 | 单机 Agent + 云端/父节点模式，部署与资源开销偏重，注册流程与「企业内部主机台账」不匹配；GPL 对后续集成有约束。 |
| Prometheus + node_exporter + Grafana | 不采用 | 三件套运维成本高，无 Windows GPU 采集，Grafana 面向通用指标而非主机台账。 |
| LibreHardwareMonitor | 可选增强 | 能读主板/风扇/电压等传感器，但需管理员权限与 .NET；本平台以 psutil + NVML 为主，预留 LHM HTTP 接入位。 |
| 自研采集 + 汇总平台 | **采用** | 核心诉求（登记、审批、跨机汇总、Agent API、托盘安装包）没有现成方案覆盖；复用成熟库完成底层采集与图表。 |

复用的成熟库：

- 采集：`psutil`（跨平台系统指标）、`nvidia-ml-py` / `nvidia-smi`（NVIDIA GPU 利用率、显存、温度、功耗、进程）。
- 被控端：`pystray` + `Pillow`（托盘）、`tkinter`（原生登记窗口）、`requests`。
- 后台：`FastAPI` + `uvicorn` + `sqlite3`（WAL 模式），单文件数据库、零外部依赖。
- 前端：`React 18` + `Vite` + `ECharts 5` + `lucide-react` + `Public Sans` 字体，自建浅色企业监控设计系统。
- 打包：`PyInstaller`（单文件 exe）+ `Inno Setup 6`（安装包、开机自启、开始菜单）。

## 3. 组成

```
┌──────────────────────────── 局域网 ────────────────────────────┐
│                                                                │
│  ┌──────────────┐   HTTPS/HTTP 上报（5s）   ┌────────────────┐  │
│  │ 被控端 Agent │ ───────────────────────► │  监控后台       │  │
│  │ 托盘 + 登记  │ ◄─────────────────────── │  FastAPI        │  │
│  └──────────────┘   注册 / 下发配置         │  SQLite (WAL)   │  │
│         ×N                                 │  WebSocket 广播 │  │
│                                            └───────┬────────┘  │
│                                                    │           │
│              ┌─────────────────────────────────────┼───────┐   │
│              │                                     │       │   │
│        ┌─────▼──────┐                       ┌──────▼────┐  │   │
│        │ 监控 Web   │                       │ 管理 Web  │  │   │
│        │ 总览/详情  │                       │ 审批/设置 │  │   │
│        └────────────┘                       └───────────┘  │   │
│              ▲                                             │   │
│              │ 只读 Agent API (X-Api-Key)                   │   │
│        ┌─────┴──────┐                                      │   │
│        │ CLI / MCP  │  ← AI Agent 查询空闲 GPU 并挑选主机    │   │
│        └────────────┘                                      │   │
└────────────────────────────────────────────────────────────────┘
```

- **服务端**：单进程。`0.0.0.0:8848`，同时提供 API、监控 Web、管理 Web、WebSocket。Windows 安装包默认以托盘程序启动，提供启动/停止/重启、打开各页面、日志与开机自启；无人值守时可用 `--headless` 注册计划任务或 Windows 服务。
- **被控端**：单文件 exe，首次运行弹出登记窗口，登记成功写入 `%ProgramData%\HostMonitor\agent.json`，随后最小化到托盘；开机自启通过注册表 `Run` 项。
- **数据**：SQLite `server/data/monitor.db`，样本默认保留 14 天，逐小时清理。

## 4. 目录结构

```
server/                 FastAPI 服务端
  app/                  main.py / db.py / auth.py / routers/ / services/
  data/                 SQLite 与密钥（运行时生成，不入库）
  requirements.txt
  tray_controller.py    系统托盘与服务生命周期
  run_server.bat
agent/                  Windows 被控端
  hwm_agent/            collector.py / registration.py / tray.py / client.py / config.py
  build/                PyInstaller 构建产物
  hwm-agent.spec
web/                    前端（Vite 多页：index.html + admin.html）
  src/dashboard/        总览与单机详情
  src/admin/            独立管理端
  src/shared/           设计系统、API 客户端、图表封装
installer/              Inno Setup 脚本与产物
tools/                  hwmctl.py（CLI）、hwm_mcp.py（MCP stdio）、simulate_fleet.py
docs/                   API 契约、设计规范、部署文档
```

## 5. 关键设计决策

### 5.1 实时性

- 被控端每 5 秒上报一次完整快照（含 top 进程）。
- 服务端每 15 秒落一条时序样本（可配置），最新快照常驻内存并广播到 WebSocket。
- Web 端通过 WebSocket 接收快照，断线自动重连；首屏用 REST 拉全量，避免瀑布请求。

### 5.2 主机状态机

```
注册 ──► pending ──(审批)──► approved ──(心跳超时)──► offline(计算态)
                └──(自动审批开启)──► approved        ▲
approved ──(管理员禁用)──► disabled ─────────────────┘
```

- `status` 为台账状态（pending / approved / disabled），持久化。
- `state` 为计算态（online / offline），由 `last_seen` 与 `offline_after_sec` 推导，不落库。
- `busy`：CPU ≥ 阈值 或 任一 GPU 利用率 ≥ 阈值 或 内存 ≥ 阈值。

### 5.3 空闲 GPU 判定（Agent API 核心）

对每台在线、已审批的主机计算候选 GPU：

```
free_mem = mem_total - mem_used
score = 0.45 * (1 - util/100)
      + 0.35 * (free_mem / mem_total)
      + 0.10 * (1 - cpu/100)
      + 0.10 * (1 - mem_pct/100)
```

过滤条件：`util <= max_gpu_util`（默认 20）、`free_mem >= min_free_gpu_mb`（默认 2048）、`cpu <= max_cpu`（默认 80）、`mem_pct <= max_mem`（默认 85）。
返回按 score 降序的候选，附 `reasons` 字段（人类/AI 可读的判定依据）。

### 5.4 安全边界

- 管理端：HttpOnly + SameSite=Lax 会话 Cookie，密码 scrypt 哈希；默认密码首次启动随机生成，写入 `data/admin-password.txt`。
- 被控端上报：每台主机独立 `agent_token`（32 字节随机，服务端只存 SHA-256）。
- Agent 只读 API：`X-Api-Key`，密钥在管理端创建/吊销，默认仅只读。
- 全部接口仅监听局域网，不内置公网暴露能力；文档提示如需公网必须前置反向代理 + TLS。

### 5.5 时间与单位

- 时间戳统一 epoch 秒（整数）；展示层按浏览器时区格式化。
- 容量单位字节（整数），速率单位 B/s；展示层做 KB/MB/GB 换算（1024 进制）。
- 温度 ℃，功耗 W，频率 MHz。

## 6. 数据保留与容量

单主机每 15 秒 1 条样本，约 5,760 条/天；20 台主机 14 天约 161 万条，SQLite 约 250–400 MB。
进程快照每台仅保留最近 120 条，自动滚动删除。离线事件写入 `events` 表并保留 90 天。
