# Agent 读取接口与 AI 集成

平台把「找一台空闲机器」抽象为只读 API，脚本、调度器、AI Agent 都可以直接调用。
所有接口均为 GET，鉴权使用管理端创建的只读 API Key。

## 1. 认证

```http
X-Api-Key: hwm_xxxxxxxxxxxxxxxxxxxxxxxx
```

或 `Authorization: Bearer hwm_xxx`。

- 默认密钥首次启动写入 `server/data/agent-api-key.txt`。
- 在管理端 `/admin/api-keys` 可创建/吊销；关闭「Agent API」后全部返回 403。
- 只读，不能修改主机或配置。

## 2. 能力清单

`GET /api/v1/meta`

返回服务地址、鉴权方式与工具列表，便于 LLM 自行发现能力。

## 3. 核心接口

### 3.1 集群概览

```bash
curl -H "X-Api-Key: $KEY" http://192.168.1.10:8848/api/v1/fleet/overview
```

```json
{
  "generated_at": 1796800000,
  "stats": {
    "total": 8, "online": 7, "busy": 3, "idle": 3, "offline": 1,
    "gpu_total": 8, "gpu_idle": 2, "cpu_avg": 31.2, "gpu_avg": 54.6
  },
  "hosts": [
    {
      "id": "fdca9cd5dbab428cbb4c9ef2efed525d",
      "display_name": "TRAIN-02",
      "group": "算法组",
      "state": "online", "busy": false, "idle": true,
      "cpu_percent": 6.9, "mem_percent": 22.2,
      "gpu_util": 4, "gpu_free_mem": 48412516352, "gpu_count": 1,
      "uptime": 180000,
      "gpus": [{"index": 0, "name": "NVIDIA RTX A6000", "util": 4, "mem_used": 2147483648,
                "mem_total": 51539607552, "temp": 35}]
    }
  ]
}
```

### 3.2 主机列表

```bash
curl -H "X-Api-Key: $KEY" \
  "http://192.168.1.10:8848/api/v1/fleet/hosts?status=online&group=算法组"
```

`status`：`approved`（默认）/ `online` / `offline`；另支持 `group`、`tag`。

### 3.3 查找空闲 GPU（推荐入口）

```bash
curl -H "X-Api-Key: $KEY" \
  "http://192.168.1.10:8848/api/v1/fleet/idle?require_gpu=true&min_free_gpu_mb=8192&max_gpu_util=15&max_cpu=70&limit=3"
```

参数：

| 参数 | 默认 | 说明 |
|------|------|------|
| `require_gpu` | true | 是否必须有 GPU |
| `min_free_gpu_mb` | 2048 | 所需最小可用显存（MB） |
| `max_gpu_util` | 20 | 允许的最大 GPU 利用率（%） |
| `max_cpu` | 80 | 允许的最大 CPU 占用（%） |
| `max_mem_pct` | 85 | 允许的最大内存占用（%） |
| `group` / `tag` | — | 限定分组/标签 |
| `limit` | 5 | 返回数量 |

响应按 `score`（0–1，越大越空闲）降序：

```json
{
  "generated_at": 1796800000,
  "criteria": {"require_gpu": true, "min_free_gpu_mb": 8192, "max_gpu_util": 15,
                "max_cpu": 70, "max_mem_pct": 85, "group": null, "limit": 3},
  "candidates": [
    {
      "host_id": "fdca9cd5dbab428cbb4c9ef2efed525d",
      "display_name": "TRAIN-02",
      "group": "算法组",
      "state": "online",
      "score": 0.93,
      "cpu_percent": 6.9,
      "mem_percent": 22.2,
      "gpus": [{"index": 0, "name": "NVIDIA RTX A6000", "util": 4,
                "mem_used": 2147483648, "mem_total": 51539607552,
                "free_mem": 48412516352, "temp": 35}],
      "reasons": ["GPU0 利用率 4%", "可用显存 45.1 GB", "CPU 负载 7%", "内存占用 22%"]
    }
  ],
  "rejected": 2
}
```

评分公式：

```
score = 0.45 × (1 − GPU 利用率)
      + 0.35 × (可用显存 / 总显存)
      + 0.10 × (1 − CPU 占用)
      + 0.10 × (1 − 内存占用)
```

### 3.4 单机详情与趋势

```bash
curl -H "X-Api-Key: $KEY" http://192.168.1.10:8848/api/v1/hosts/<host_id>
curl -H "X-Api-Key: $KEY" "http://192.168.1.10:8848/api/v1/hosts/<host_id>/series?range=6h"
curl -H "X-Api-Key: $KEY" "http://192.168.1.10:8848/api/v1/hosts/<host_id>/processes?limit=20&sort=mem"
```

`range`：`1h` / `6h` / `24h` / `7d`。

## 4. 典型工作流：给空闲 GPU 下发任务

```text
1. GET /api/v1/fleet/idle?min_free_gpu_mb=8192&max_gpu_util=15
   → 取 score 最高且 gpus[*].free_mem 满足要求的候选
2. GET /api/v1/hosts/{id}/series?range=1h
   → 确认最近 1 小时没有持续爬升（避免刚好在任务间隙）
3. GET /api/v1/hosts/{id}
   → 记录主机名、GPU 索引、可用显存、进程列表
4. 通过你自己的调度通道（SSH / 任务队列 / RPC）下发任务
5. 任务启动后再次 GET /api/v1/fleet/idle 或 host_detail 复核 GPU 占用上升
```

注意：

- `idle` 经过「空闲窗口」过滤（默认 30 分钟无高负载），但仍只是查询时快照，主机可能在查询后立刻被占用；关键任务建议在调度侧做抢占或重试。
- 主机 `state=online` 只代表 30 秒内有心跳，不代表网络文件系统、许可证等业务条件可用。
- 需要长期独占时，请在调度系统中登记占用，而不是仅依赖本监控。

## 5. 命令行

```powershell
python tools/hwmctl.py overview
python tools/hwmctl.py hosts --group 算法组
python tools/hwmctl.py idle --min-free-gpu-mb 8192 --max-gpu-util 15
python tools/hwmctl.py pick --min-free-gpu-mb 8192 --json     # 只输出最佳候选，供脚本消费
python tools/hwmctl.py host TRAIN-02 --json
python tools/hwmctl.py series TRAIN-02 --range 6h
```

环境变量：

```powershell
$env:HWM_SERVER = "http://192.168.1.10:8848"
$env:HWM_API_KEY = "hwm_xxx"
```

`pick` 默认输出制表符分隔：`主机名 \t 主机ID \t GPU索引 \t 评分`；加 `--json` 输出完整候选对象。

## 6. MCP 接入

`tools/hwm_mcp.py` 是一个零依赖的 MCP stdio 服务，暴露 5 个工具：

| 工具 | 作用 |
|------|------|
| `fleet_overview` | 集群概览与每台主机负载 |
| `list_hosts` | 按状态/分组/标签列主机 |
| `find_idle_host` | 空闲 GPU 候选与推荐理由 |
| `host_detail` | 单机硬件、GPU、进程详情 |
| `host_series` | 单机时序趋势 |

配置示例（Claude Desktop / DSH / Cursor 等通用 `mcpServers` 结构）：

```json
{
  "mcpServers": {
    "host-monitor": {
      "command": "python",
      "args": ["C:/Users/Administrator/PycharmProjects/硬件实时监控/tools/hwm_mcp.py"],
      "env": {
        "HWM_SERVER": "http://192.168.1.10:8848",
        "HWM_API_KEY": "hwm_xxx"
      }
    }
  }
}
```

DeepSeek Harness（DSH）可在 `~/.dsh/profiles/<profile>/cordis.patch.yml` 中追加 MCP server 行，或直接在
支持 MCP 的客户端里粘贴上面的配置。服务通过 `HWM_SERVER` / `HWM_API_KEY` 取配置；未设置时会回退读取
`server/data/agent-api-key.txt`（仅本机开发方便，生产请显式配置）。

验证：

```powershell
'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{}}}' |
  python tools/hwm_mcp.py
```

应返回 `serverInfo.name = host-monitor`。

## 7. 直接嵌入 Python

```python
import requests

BASE = "http://192.168.1.10:8848"
HEADERS = {"X-Api-Key": "hwm_xxx"}

def pick_idle_gpu(min_free_gb: float = 8, max_util: int = 15):
    resp = requests.get(
        f"{BASE}/api/v1/fleet/idle",
        headers=HEADERS,
        params={"min_free_gpu_mb": int(min_free_gb * 1024), "max_gpu_util": max_util, "limit": 5},
        timeout=10,
    )
    resp.raise_for_status()
    candidates = resp.json()["candidates"]
    return candidates[0] if candidates else None

best = pick_idle_gpu()
if best:
    gpu = best["gpus"][0]
    print(f"下发到 {best['display_name']} (GPU{gpu['index']}, 可用 {gpu['free_mem'] / 1024**3:.1f} GB)")
```
