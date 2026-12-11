# 验收记录

## 环境

| 项目 | 值 |
|------|----|
| 服务端 | Windows 11 Pro / Python 3.10.10 / FastAPI 0.162.5 / Uvicorn 0.52.1 |
| 前端 | Node 22.23.2 / pnpm 11.7.0 / Vite 6 / ECharts 5 |
| 被控端 | Windows 11 Pro / i7-14700K / 32 GB / GTX 1050 Ti + UHD 770 |
| 打包 | PyInstaller 6.19 / Inno Setup 6 |
| 浏览器 | Chrome headless（Playwright）1440×1000、1680×1250 |

## 自动化测试

### 1. 服务端端到端（`tools/smoke_test.py`）

28 项全部通过：

- 健康检查、错误口令拒绝、管理员登录、会话校验
- 被控端注册、令牌下发、上报、错误令牌拒绝
- 总览包含主机、在线状态、GPU 聚合
- 单机详情、进程快照、单机时序、整队时序
- 进程接口、内存构成
- Agent API 鉴权、主机列表、空闲 GPU 查询、评分与理由、自描述
- 管理端主机列表、CSRF 头校验、编辑主机、读取设置
- WebSocket 快照推送
- 删除测试主机

### 2. 管理流程（`tools/test_flows.py`）

16 项全部通过：

- 正常注册、重复注册 409
- 注册码缺失/错误 403、正确注册码 201
- 自动审批关闭时注册为 pending，不出现在总览，管理端可见
- 审批后进入总览
- 重置令牌、待审批主机可重新登记
- 禁用/启用
- 设置恢复

### 3. 被控端采集自检

真实机器采集结果：

- CPU 28 逻辑核，per-core 分布正常（修复了两次采样导致的 0/尖峰交替）
- 内存 32 GB、4 个磁盘分区
- NVIDIA GTX 1050 Ti：利用率、显存、温度、风扇、驱动
- Intel UHD 770：型号与显存，利用率留空（`—`）
- Top 40 进程，CPU/内存/用户名/路径
- 网络 6 个接口与速率
- 断网/令牌失效重连、托盘菜单、开机自启

## 视觉验收

截图见 `shots/`：

- `overview.png`：总览，9 台主机、8 个 KPI、整队趋势、GPU 资源板、主机清单、事件
- `detail.png`：单机详情，四仪表、四时序图、内存环形图、进程表、显卡明细、硬件配置
- `admin-hosts.png` / `admin-settings.png`：独立管理端
- `admin-login.png`、`admin-approvals.png`、`admin-api-keys.png`、`admin-audit.png`
- `api-docs.png`：独立 API 文档页
- `agent/screenshots/exe_register_window.png`：被控端登记窗口
- `agent/screenshots/tray_menu_exe.png`：托盘菜单

检查项：无 emoji、无渐变、无大面积彩色块；中文字体与等宽数字；表格对齐；
1440 / 1024 宽度下无溢出；弹窗无遮挡；图表坐标轴标签完整。

## 空闲窗口判定

- 默认 `idle_window_min=30`；管理端「系统设置 → 空闲窗口」可调 1–1440 分钟。
- 单元测试：1 分钟前出现高峰时，30 分钟窗口下 `idle=false`、1 分钟窗口下 `idle=true`；高峰已过 31 分钟则 `idle=true`。
- `/api/v1/fleet/idle` 返回 `criteria.idle_window_min`，并排除窗口内出现繁忙的候选主机。
- `tools/smoke_test.py` 28/28、`tools/test_flows.py` 16/16 通过；服务端单文件与安装包已重新构建。
- `hosts.last_busy_at` 已持久化；实测高峰→波谷后重启服务，`idle` 仍为 false，`last_busy_at` 保留。
- GPU 资源板：逐卡记录 `gpu_last_active_json`；GPU 利用率从 95% 回落到 3% 后，`gpu.idle=false`；重启后仍为 false，`gpu_idle` 不计入该卡。
- 构建标记 `2026-12-11-busy-tag` 可通过 `/healthz` 的 `build` 字段确认。

## 占用口径切换

- GPU 资源板与主机清单分别提供「窗口峰值 / 全局瞬时」切换，默认窗口峰值；选择写入 `localStorage`，互不影响。
- Playwright 实测：主机清单与 GPU 资源板的切换条可在「窗口峰值 / 全局瞬时」之间切换；窗口峰值取窗口内最大值，不再用平均值。
- 峰值来自 `samples` 与 `gpu_samples` 的最近 `idle_window_min` 分钟；无样本时前端回退当前值。
- 主机清单左侧状态在窗口峰值模式按峰值计算，在全局瞬时模式按当前值计算；GPU 资源板已移除「仅看空闲」，切换条位于原按钮位置。

## 服务端托盘与启动方式

- `hwm-server.exe --tray`：服务在后台线程启动，`/healthz` 返回 200；通知区域出现「Host Monitor 服务端」图标，托盘菜单包含状态、打开监控总览/管理配置/API 文档、数据目录、日志、开机自启、重启、退出。
- 托盘「退出」：服务正常停止，8849 测试端口关闭；无残留 uvicorn 线程。
- `hwm-server.exe --headless`：无托盘启动，`/healthz` 返回 200，供计划任务/Windows 服务使用。
- 开机自启注册表读写：`HKCU\...\Run` 的 `HostMonitorServer` 值可写入、读取、删除。
- 安装包：默认勾选「开机自动启动」，创建开始菜单「启动 Host Monitor 服务」和桌面快捷方式；安装器编译通过（本机未执行覆盖安装，避免影响现有服务）。
- 与服务端安装包一致，托盘图标使用 `server/assets/server.ico`；单文件约 33 MB。

## autorun 集成

- 新增 `POST /api/agent/autorun`，使用 Agent 令牌归属主机；autorun 自动读取 `%ProgramData%\HostMonitor\agent.json`，每 10 秒同步运行中程序的显存。
- 服务端按显存排序取最高程序；`MSST API (7862)` 入库时规范为 `MSST API`，GPU 资源板只在主机繁忙时显示标签；空闲主机即使有 autorun 快照也不显示。90 秒未更新自动隐藏。
- 实测：向繁忙 RENDER-01 与空闲 TRAIN-02 同时上报 1814 MiB 的 `MSST API (7862)`，GPU 资源板只在 RENDER-01 显示标签，TRAIN-02 无标签；`top.display_name=MSST API`。
- autorun 已在 `dist/autorun_app/autorun_app.exe` 重新构建，集成模块为 `autorun_app/monitor_bridge.py`。

## 图标主题

- 程序 / 托盘 / 安装包统一改为浅色图标：白色圆角底 + 品牌蓝三柱，与 `web/public/favicon.svg` 一致。
- 已从 `hwm-agent.exe`、`hwm-server.exe`、两个安装包中提取图标核对，均为浅色版本；服务端托盘加载 `server/assets/server.ico`。
- 旧版 Windows 图标缓存可能在覆盖安装后短暂显示旧深色图标，重启资源管理器或重新登录即可刷新。

## 打包产物

| 产物 | 路径 | 大小 |
|------|------|------|
| 被控端安装包 | `installer/Output/HostMonitor-Agent-Setup-1.0.0-light.exe` | 约 19.7 MB |
| 被控端单文件 | `agent/dist/hwm-agent.exe` | 约 18.2 MB |
| 服务端安装包 | `installer/Output/HostMonitor-Server-Setup-1.0.0-light.exe` | 约 34.4 MB |
| 服务端单文件 | `server/dist/hwm-server.exe` | 约 33.0 MB |
| 前端构建 | `web/dist/` | 约 1.5 MB |

## 已知限制

- Windows 消费级平台通常不暴露 CPU 温度，显示 `—`；GPU 温度来自 NVML。
- Intel/AMD 核显只有型号与显存，无利用率。
- 进程 CPU 为 psutil 语义，可超过 100%（多核累计）。
- 演示数据可用 `tools/simulate_fleet.py` 重建，`tools/reset_demo.py --yes` 清理。
