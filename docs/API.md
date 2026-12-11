# API 契约 v1

> 字段级在线文档：/api-docs（无需登录）。本文档保留为开发契约与设计记录。

所有接口前缀 `/api`。服务默认监听 `http://0.0.0.0:8848`。
请求/响应均为 `application/json; charset=utf-8`。时间为 epoch 秒（整数）。容量为字节。

## 0. 认证

| 身份 | 方式 | 说明 |
|------|------|------|
| 被控端 Agent（写） | `X-Agent-Token: <token>` + body 内 `agent_id` | 注册后发放 |
| 只读 Agent API | `X-Api-Key: <key>` 或 `Authorization: Bearer <key>` | 管理端创建 |
| 管理端 | HttpOnly Cookie `hwm_session`（登录后自动携带） | 12 小时 |
| Web 监控端 | 无需认证（局域网只读） | 可用 `--auth` 参数开启 |

错误格式统一：

```json
{"error": {"code": "invalid_token", "message": "被控端令牌无效或已被吊销"}}
```

HTTP 状态码：400 参数错误、401 未认证、403 无权限/未审批、404 不存在、409 冲突、429 频率限制、500 服务端错误。

---

## 1. 被控端接口

### 1.1 注册

`POST /api/agent/register`

```json
{
  "agent_version": "1.0.0",
  "enrollment_key": "可选，服务端开启注册码时必填",
  "display_name": "RENDER-01",
  "group": "渲染组",
  "owner": "张工",
  "note": "主力渲染机",
  "host": {
    "hostname": "DESKTOP-8K2",
    "os": "Windows 11 专业版",
    "os_version": "10.0.26100",
    "arch": "AMD64",
    "cpu_model": "Intel(R) Core(TM) i9-14900K",
    "cpu_cores": 24,
    "cpu_threads": 32,
    "mem_total": 68719476736,
    "boot_time": 1700000000,
    "ip": "192.168.1.21",
    "macs": ["AA:BB:CC:DD:EE:FF"],
    "gpus": [{"index": 0, "name": "NVIDIA GeForce RTX 4090", "memory_total": 25769803776, "vendor": "nvidia"}],
    "disks": [{"device": "C:", "mountpoint": "C:\\", "total": 1024209543168, "fstype": "NTFS"}]
  }
}
```

响应 `201`：

```json
{
  "agent_id": "9f1c…32hex",
  "agent_token": "64hex",
  "status": "approved",
  "server_time": 1700000000,
  "report_interval": 5,
  "message": "主机已登记"
}
```

- `auto_approve=false` 时 `status = "pending"`，Agent 仍上报但 Web 不展示（管理端可审批）。
- 同一 `hostname + macs` 重复注册且已有 token 时，返回 `409 duplicate_host`，附 `existing_hint`（管理员可重置令牌）。

### 1.2 心跳/上报

`POST /api/agent/report`，头 `X-Agent-Token`

```json
{
  "agent_id": "9f1c…",
  "agent_version": "1.0.0",
  "timestamp": 1700000000,
  "metrics": {
    "cpu": {"percent": 31.2, "per_core": [12.1, 44.0], "freq_mhz": 4200, "temp_c": 58.0},
    "memory": {"total": 68719476736, "used": 24696061952, "available": 44023414784, "percent": 35.9,
               "swap_total": 8589934592, "swap_used": 1073741824},
    "gpus": [{"index": 0, "name": "NVIDIA GeForce RTX 4090", "vendor": "nvidia",
              "util": 3, "mem_used": 1073741824, "mem_total": 25769803776,
              "mem_percent": 4.2, "temp": 41, "power_w": 22.5, "fan_percent": 30,
              "encoder": 0, "decoder": 0}],
    "disks": [{"device": "C:", "mountpoint": "C:\\", "total": 1024209543168,
               "used": 512000000000, "percent": 50.0, "read_bps": 102400, "write_bps": 204800}],
    "network": {"rx_bps": 1200.5, "tx_bps": 800.2,
                "interfaces": [{"name": "以太网", "rx_bps": 1200.5, "tx_bps": 800.2, "ip": "192.168.1.21"}]},
    "disk_io": {"read_bps": 102400, "write_bps": 204800},
    "system": {"uptime": 123456, "process_count": 231, "thread_count": 3120, "boot_time": 1699990000,
               "top_cpu_process": "Blender", "top_mem_process": "chrome"}
  },
  "processes": [
    {"pid": 1234, "name": "blender.exe", "cpu": 320.5, "mem": 2147483648, "user": "zhang", "exe": "C:\\Program Files\\Blender\\blender.exe"}
  ],
  "gpu_processes": [
    {"pid": 1234, "name": "blender.exe", "gpu_index": 0, "mem": 1073741824}
  ]
}
```

响应 `200`：`{"ok": true, "status": "approved", "server_time": 1700000000, "report_interval": 5, "message": ""}`

- `processes` 最多 40 条，按 CPU 降序；服务端只保留最近一次快照。
- 未审批主机上报返回 `200` 但 `status: "pending"`，服务端丢弃样本。

### 1.3 获取下发配置

`GET /api/agent/config`（`X-Agent-Token`）→ `{"report_interval": 5, "collect_processes": true, "server_time": …}`

### 1.4 autorun 程序显存同步

`POST /api/agent/autorun`（`X-Agent-Token`）

```json
{"programs": [{"program_id": "uuid", "name": "MSST API (7862)", "pid": 7862, "gpu_mem_mib": 1814, "status": "running"}]}
```

服务端按令牌归属主机保存快照，GPU 资源板仅在主机繁忙时于主机名后显示显存最高的程序；空闲主机不显示。展示名会去掉末尾 `(7862)` 端口，90 秒未更新视为过期。autorun 自动读取 `%ProgramData%\HostMonitor\agent.json`，未安装 Agent 时跳过。

### 1.5 注销

`POST /api/agent/unregister`（`X-Agent-Token`）→ `{"ok": true}`

---

## 2. Web 监控接口（只读）

### 2.1 总览

`GET /api/overview`

```json
{
  "generated_at": 1700000000,
  "site_name": "音乐制作部 · 算力资源监控",
  "stats": {
    "total": 8, "online": 6, "busy": 3, "idle": 2, "offline": 2, "pending": 1,
    "gpu_total": 10, "gpu_idle": 6, "gpu_util_avg": 22.1,
    "cpu_avg": 31.2, "gpu_avg": 18.4,
    "mem_used": 123456789, "mem_total": 549755813888
  },
  "hosts": [HostSummary],
  "events": [Event]
}
```

`HostSummary`：

```json
{
  "id": "9f1c…",
  "display_name": "RENDER-01",
  "hostname": "DESKTOP-8K2",
  "group": "渲染组",
  "owner": "张工",
  "tags": ["4090", "渲染"],
  "status": "approved",
  "state": "online",
  "busy": false,
  "idle": true,
  "ip": "192.168.1.21",
  "os": "Windows 11 专业版",
  "agent_version": "1.0.0",
  "last_seen": 1700000000,
  "uptime": 123456,
  "cpu": {"model": "Intel…", "cores": 24, "threads": 32, "percent": 31.2, "temp": 58.0},
  "memory": {"total": 68719476736, "used": 24696061952, "percent": 35.9},
  "gpus": [{"index": 0, "name": "NVIDIA GeForce RTX 4090", "util": 3, "mem_used": 1073741824,
            "mem_total": 25769803776, "mem_percent": 4.2, "temp": 41, "power_w": 22.5, "fan_percent": 30}],
  "gpu_util": 3, "gpu_mem_percent": 4.2, "gpu_free_mem": 24696061952,
  "disks": [{"device": "C:", "percent": 50.0, "total": 1024209543168, "used": 512000000000}],
  "disk_percent": 50.0,
  "net": {"rx_bps": 1200.5, "tx_bps": 800.2},
  "process_count": 231,
  "top_process": {"name": "blender.exe", "cpu": 320.5},
  "spark": {"cpu": [31.2, …60 点], "gpu": [3, …], "mem": [35.9, …]},
  "peak_cpu": 38.1, "peak_gpu": 41.5, "peak_mem": 36.2, "peak_mem_used": 24800000000,
  "peak_window_min": 30
}

`peak_*` 为最近 `idle_window_min` 分钟内的峰值占用；GPU 还包含 `peak_util`、`peak_mem_used`、`peak_mem_percent`、`peak_temp`。前端「窗口峰值 / 全局瞬时」只切换展示口径，不改变采集。
```

`Event`：`{"id": 12, "ts": 1700000000, "host_id": "…", "host_name": "RENDER-01", "level": "info|warn|crit", "kind": "online|offline|registered|approved|disabled|busy|overheat", "message": "主机上线"}`

### 2.2 主机列表

`GET /api/hosts?status=approved&group=渲染组&q=render&sort=cpu|gpu|mem|name&order=asc|desc`
→ `{"hosts": [HostSummary], "generated_at": …}`（默认只返回 approved；`status=all` 返回全部）

### 2.3 单机详情

`GET /api/hosts/{id}`

```json
{
  "host": HostSummary + {
    "arch": "AMD64", "boot_time": 1699990000, "macs": ["…"], "created_at": 1699900000,
    "note": "", "address": "192.168.1.21", "cpu_model": "Intel…",
    "swap": {"total": 8589934592, "used": 1073741824},
    "agent_version": "1.0.0"
  },
  "latest": {
    "ts": 1700000000,
    "cpu": {"percent": 31.2, "per_core": [12.1, 44.0], "freq_mhz": 4200, "temp_c": 58.0},
    "memory": {"total": 68719476736, "used": 24696061952, "available": 44023414784, "percent": 35.9,
               "swap_total": 8589934592, "swap_used": 1073741824},
    "gpus": [ {…同上，含 encoder/decoder} ],
    "disks": [ {…含 read_bps/write_bps/fstype} ],
    "network": {"rx_bps": 1200.5, "tx_bps": 800.2, "interfaces": […]},
    "system": {"uptime": 123456, "process_count": 231, "thread_count": 3120, "boot_time": …}
  },
  "processes": [
    {"pid": 1234, "name": "blender.exe", "cpu": 320.5, "mem": 2147483648, "user": "zhang", "exe": "…"}
  ],
  "gpu_processes": [{"pid": 1234, "name": "blender.exe", "gpu_index": 0, "mem": 1073741824}]
}
```

### 2.4 单机时序

`GET /api/hosts/{id}/series?range=1h|6h|24h|7d`

```json
{
  "host_id": "…", "range": "1h", "step": 15,
  "points": [
    {"ts": 1700000000, "cpu": 31.2, "mem": 35.9, "gpu": 3, "gpu_mem": 4.2,
     "net_rx": 1200.5, "net_tx": 800.2, "disk_read": 102400, "disk_write": 204800,
     "temp": 58.0, "gpu_temp": 41}
  ]
}
```

采样步长：`1h→15s`、`6h→60s`、`24h→300s`、`7d→1800s`（取区间内均值）。

### 2.5 整队时序（多主机折线）

`GET /api/fleet/series?range=1h&metric=cpu|gpu|mem|net&host_ids=a,b,c`

```json
{"range": "1h", "step": 60, "metric": "cpu",
 "series": [{"host_id": "…", "name": "RENDER-01", "points": [[1700000000, 31.2], …]}]}
```

### 2.6 进程

`GET /api/hosts/{id}/processes?limit=20&sort=cpu|mem&group=name|process`

```json
{"ts": 1700000000,
 "processes": [{"pid": 1234, "name": "blender.exe", "cpu": 320.5, "mem": 2147483648,
                "user": "zhang", "exe": "…", "instances": 1}],
 "by_name": [{"name": "blender.exe", "cpu": 320.5, "mem": 2147483648, "instances": 1}]}
```

### 2.7 内存构成（环形图）

`GET /api/hosts/{id}/memory-breakdown`

```json
{"ts": 1700000000, "total": 68719476736, "system": 8589934592,
 "items": [{"name": "浏览器", "mem": 4294967296, "percent": 6.25, "instances": 3}]}
```

`system` = 总内存 − 各进程 RSS 之和（近似内核/缓存/共享占用），前端合并为「系统与缓存」。

### 2.8 事件

`GET /api/events?limit=30&host_id=…` → `{"events": [Event]}`

### 2.9 实时推送

`GET /ws/live`（WebSocket）

- 连接后立即推送 `{"type":"snapshot","generated_at":…,"stats":{…},"hosts":[HostSummary]}`。
- 之后每 3 秒推送一次服务端内存中的最新快照；有状态变化（上下线/审批）时随下一次推送生效。
- 推送节拍（3 秒）独立于 Agent 上报间隔（默认 5 秒）：页面每 3 秒刷新，但同一主机数据最多每 5 秒变化一次，重复快照属正常现象。
- 客户端可发 `{"type":"ping"}`，服务端回 `{"type":"pong"}`。

---

## 3. Agent 只读 API（供 AI Agent / 脚本调用）

认证：`X-Api-Key`。全部为 GET。

### 3.1 能力清单（供 LLM 自描述）

`GET /api/v1/meta`

```json
{
  "name": "Host Monitor Agent API", "version": "1.0.0",
  "base_url": "http://192.168.1.10:8848",
  "tools": [
    {"name": "fleet_overview", "method": "GET", "path": "/api/v1/fleet/overview",
     "description": "查看全部在线主机的汇总负载与状态"},
    {"name": "list_hosts", "method": "GET", "path": "/api/v1/fleet/hosts",
     "params": ["status", "group", "tag"], "description": "列出主机及其最新指标"},
    {"name": "find_idle_gpu", "method": "GET", "path": "/api/v1/fleet/idle",
     "params": ["min_free_gpu_mb", "max_gpu_util", "max_cpu", "max_mem_pct", "require_gpu", "group", "limit"],
     "description": "按空闲程度排序返回可下发任务的主机与 GPU 候选"},
    {"name": "host_detail", "method": "GET", "path": "/api/v1/hosts/{id}", "description": "单机完整指标与进程"},
    {"name": "host_series", "method": "GET", "path": "/api/v1/hosts/{id}/series", "params": ["range"], "description": "单机历史负载"}
  ]
}
```

### 3.2 总览

`GET /api/v1/fleet/overview` → `{"generated_at":…, "stats":{…}, "hosts":[{id,display_name,group,state,busy,cpu_percent,gpu_util,mem_percent,uptime,gpus:[{index,name,util,mem_used,mem_total,temp}]}]}`

### 3.3 主机列表

`GET /api/v1/fleet/hosts?status=online&group=&tag=` → `{"hosts": [ …精简 HostSummary… ], "count": 6}`

精简字段：`id, display_name, hostname, group, state, busy, idle, cpu_percent, mem_percent, gpu_util, gpu_free_mem, gpu_count, uptime, last_seen, ip`

### 3.4 空闲 GPU 查询（核心）

`GET /api/v1/fleet/idle?require_gpu=true&min_free_gpu_mb=4096&max_gpu_util=20&max_cpu=80&max_mem_pct=85&group=&limit=5`

```json
{
  "generated_at": 1700000000,
  "criteria": {"require_gpu": true, "min_free_gpu_mb": 4096, "max_gpu_util": 20,
               "max_cpu": 80, "max_mem_pct": 85, "group": null},
  "candidates": [
    {
      "host_id": "9f1c…", "display_name": "RENDER-01", "group": "渲染组",
      "state": "online", "score": 0.91,
      "cpu_percent": 8.2, "mem_percent": 24.1,
      "gpus": [{"index": 0, "name": "NVIDIA GeForce RTX 4090", "util": 2,
                "mem_used": 1073741824, "mem_total": 25769803776,
                "free_mem": 23, "temp": 41}],
      "reasons": ["GPU0 利用率 2%", "可用显存 23.0 GB", "CPU 负载 8%"]
    }
  ],
  "rejected": 3
}
```

- `require_gpu=false` 时返回无 GPU 主机（`gpus: []`）。
- `score` 保留两位小数，越大越空闲。
- 候选主机还会检查「空闲窗口」：最近 `idle_window_min` 分钟（默认 30）内不能出现过繁忙阈值；周期性高峰不会立即被当作空闲。从未出现过繁忙的主机不受窗口限制。
- GPU 资源板的 `gpu_idle` 使用同一空闲窗口：当前利用率 ≤10% 且窗口内未出现 >10% 的使用；
- 只有上报了 `util` 的 GPU 参与候选与 `gpu_total` 统计；Intel/AMD 集显与未知驱动的显卡会被跳过，避免被误判为「0% 空闲」。集显信息仍保留在单机详情的硬件配置中。

### 3.5 单机

`GET /api/v1/hosts/{id}` → `{"host": HostSummary, "latest": {…}, "processes": […]}`
`GET /api/v1/hosts/{id}/series?range=1h` → 同 2.4
`GET /api/v1/hosts/{id}/processes?limit=20` → 同 2.6

---

## 4. 管理端接口

前缀 `/api/admin`，除 `login` 外均需 Cookie。

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/admin/login` | `{"password":"…"}` → `{"ok":true,"must_change_password":false}` |
| POST | `/api/admin/logout` | 清 Cookie |
| GET | `/api/admin/session` | `{"authenticated":true,"username":"admin","site_name":"…","must_change_password":false}` |
| POST | `/api/admin/password` | `{"current":"…","next":"…"}` |
| GET | `/api/admin/hosts?status=all` | 全量主机（含 pending/disabled，含 token 前缀、创建时间） |
| PATCH | `/api/admin/hosts/{id}` | `{"display_name","group","owner","note","tags":[],"status"}` |
| POST | `/api/admin/hosts/{id}/approve` | 审批通过 → `{"ok":true}` |
| POST | `/api/admin/hosts/{id}/disable` | 禁用 |
| POST | `/api/admin/hosts/{id}/enable` | 启用 |
| POST | `/api/admin/hosts/{id}/reset-token` | 重置令牌，返回新 token 一次 |
| DELETE | `/api/admin/hosts/{id}` | 删除主机及数据 |
| GET | `/api/admin/settings` | 全量设置 |
| PUT | `/api/admin/settings` | 部分更新，返回新设置 |
| GET | `/api/admin/api-keys` | `{"keys":[{"id","name","prefix","created_at","last_used_at","enabled"}]}` |
| POST | `/api/admin/api-keys` | `{"name":"调度器"}` → `{"id","name","key":"hwm_…","prefix":…}`（仅此一次返回明文） |
| DELETE | `/api/admin/api-keys/{id}` | 吊销 |
| GET | `/api/admin/audit?limit=50` | `{"logs":[{"id","ts","actor","action","target","detail"}]}` |
| GET | `/api/admin/stats` | 数据库大小、样本数、运行时长、版本 |

`GET /api/admin/settings`：

```json
{
  "site_name": "音乐制作部 · 算力资源监控",
  "report_interval_sec": 5,
  "offline_after_sec": 30,
  "sample_interval_sec": 15,
  "retention_days": 14,
  "auto_approve": true,
  "require_enrollment_key": false,
  "enrollment_key": "",
  "cpu_busy_threshold": 70,
  "gpu_busy_threshold": 60,
  "mem_busy_threshold": 85,
  "idle_window_min": 30,
  "agent_api_enabled": true,
  "default_range": "1h"
}
```

`PATCH /api/admin/hosts/{id}` 请求体所有字段可选；`tags` 为字符串数组；`status` 仅允许 `pending|approved|disabled`。

---

## 5. 静态资源

| 路径 | 内容 |
|------|------|
| `/`、`/host/*` | 监控端 SPA（`web/dist/index.html`） |
| `/admin`、`/admin/*` | 管理端 SPA（`web/dist/admin.html`） |
| `/assets/*` | 构建产物 |
| `/api/docs` | OpenAPI 交互文档（禁用于生产可关） |
| `/healthz` | `{"ok":true,"version":"1.0.0"}` |

## 6. 兼容与版本

- 被控端上报结构向后兼容：新增字段忽略，缺失字段置 null。
- `/api/v1` 为 Agent 只读 API 的稳定版本；破坏性变更提升主版本。
