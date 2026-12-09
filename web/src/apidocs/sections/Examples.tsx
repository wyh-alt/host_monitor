import { Callout, CodeBlock, DocSection, FieldTable, InlineCode } from "../components";

export function ExampleSections() {
  return (
    <>
      <DocSection
        id="example-curl"
        title="接入示例 · curl"
        lead="以下流程演示「找到空闲 GPU 主机 → 复核详情 → 记录结果」的完整调用顺序。"
      >
        <CodeBlock
          lang="bash"
          title="1. 找空闲 GPU"
          code={`export HWM=http://192.168.1.10:8848
export KEY=hwm_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

curl -s -H "X-Api-Key: $KEY" \\
  "$HWM/api/v1/fleet/idle?min_free_gpu_mb=8192&max_gpu_util=15&limit=3" | jq`}
        />
        <CodeBlock
          lang="bash"
          title="2. 复核主机详情"
          code={`HOST=fdca9cd5dbab428cbb4c9ef2efed525d
curl -s -H "X-Api-Key: $KEY" "$HWM/api/v1/hosts/$HOST" | jq '{host: .host.display_name, gpus: .host.gpus, top: .processes[:5]}'`}
        />
        <CodeBlock
          lang="bash"
          title="3. 查看最近一小时趋势"
          code={`curl -s -H "X-Api-Key: $KEY" \\
  "$HWM/api/v1/hosts/$HOST/series?range=1h" | jq '.points[-5:]'`}
        />
        <CodeBlock
          lang="bash"
          title="4. 查询集群概览"
          code={`curl -s -H "X-Api-Key: $KEY" "$HWM/api/v1/fleet/overview" \\
  | jq '{stats, hosts: [.hosts[] | {display_name, state, cpu_percent, gpu_util}]}'`}
        />
      </DocSection>

      <DocSection
        id="example-python"
        title="接入示例 · Python"
        lead="使用标准 requests 库即可；返回结构与本文档一致。"
      >
        <CodeBlock
          lang="python"
          title="挑选空闲 GPU 并复核"
          code={`import requests

BASE = "http://192.168.1.10:8848"
HEADERS = {"X-Api-Key": "hwm_xxx"}

def pick_idle_gpu(min_free_gb=8, max_util=15):
    resp = requests.get(
        f"{BASE}/api/v1/fleet/idle",
        headers=HEADERS,
        params={
            "min_free_gpu_mb": int(min_free_gb * 1024),
            "max_gpu_util": max_util,
            "max_cpu": 70,
            "limit": 5,
        },
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["candidates"]

def host_detail(host_id):
    resp = requests.get(f"{BASE}/api/v1/hosts/{host_id}", headers=HEADERS, timeout=10)
    resp.raise_for_status()
    return resp.json()

best = pick_idle_gpu()
if not best:
    raise SystemExit("没有空闲 GPU")

candidate = best[0]
gpu = max(candidate["gpus"], key=lambda g: g["free_mem"])
detail = host_detail(candidate["host_id"])

print(f"目标主机：{candidate['display_name']} ({candidate['host_id']})")
print(f"GPU{gpu['index']} 可用 {gpu['free_mem'] / 1024**3:.1f} GB，利用率 {gpu['util']}%")
print(f"最近进程：{[p['name'] for p in detail['processes'][:5]]}")`}
        />
        <Callout tone="tip" title="生产建议">
          查询与真正下发之间可能被其他任务抢占。关键任务请在调度系统中做原子占位，或下发后立即复查 GPU 利用率是否上升。
        </Callout>
      </DocSection>

      <DocSection
        id="example-cli"
        title="接入示例 · 命令行"
        lead="tools/hwmctl.py 是零第三方依赖的 CLI，适合人工排查与 Shell 脚本。"
      >
        <CodeBlock
          lang="powershell"
          title="常用命令"
          code={`# 集群概览
python tools/hwmctl.py overview

# 按分组列主机
python tools/hwmctl.py hosts --group 算法组

# 查找空闲 GPU（阈值可调）
python tools/hwmctl.py idle --min-free-gpu-mb 8192 --max-gpu-util 15

# 只输出最佳候选，供脚本消费：主机名 \t ID \t GPU序号 \t 评分
python tools/hwmctl.py pick --min-free-gpu-mb 8192 --json

# 单机详情 / 时序
python tools/hwmctl.py host TRAIN-02
python tools/hwmctl.py series TRAIN-02 --range 6h`}
        />
        <FieldTable
          rows={[
            { name: "--server", type: "string", req: "可选", desc: "监控服务地址；也可用环境变量 HWM_SERVER。" },
            { name: "--api-key", type: "string", req: "可选", desc: "只读密钥；也可用 HWM_API_KEY 或本机数据目录中的默认密钥。" },
            { name: "--json", type: "boolean", req: "可选", desc: "输出原始 JSON，便于交给 jq 或其他程序。" },
            { name: "--no-color", type: "boolean", req: "可选", desc: "禁用 ANSI 颜色，适合重定向到文件。" }
          ]}
        />
        <CodeBlock
          lang="bash"
          title="Shell 中直接取结果"
          code={`TARGET=$(python tools/hwmctl.py pick --min-free-gpu-mb 8192 --json | jq -r '.display_name')
echo "下发到 $TARGET"`}
        />
      </DocSection>

      <DocSection
        id="example-mcp"
        title="接入示例 · MCP"
        lead="tools/hwm_mcp.py 是零依赖 MCP stdio 服务，把监控能力暴露为 5 个工具，可接入 Claude Desktop、DSH、Cursor 等。"
      >
        <FieldTable
          rows={[
            { name: "fleet_overview", type: "tool", req: "—", desc: "集群概览与每台主机负载。" },
            { name: "list_hosts", type: "tool", req: "—", desc: "按状态 / 分组 / 标签列主机。" },
            { name: "find_idle_host", type: "tool", req: "—", desc: "空闲 GPU 候选与推荐理由。" },
            { name: "host_detail", type: "tool", req: "—", desc: "单机硬件、GPU、进程详情。" },
            { name: "host_series", type: "tool", req: "—", desc: "单机时序趋势。" }
          ]}
        />
        <CodeBlock
          lang="json"
          title="mcpServers 配置"
          code={`{
  "mcpServers": {
    "host-monitor": {
      "command": "python",
      "args": ["C:/path/to/tools/hwm_mcp.py"],
      "env": {
        "HWM_SERVER": "http://192.168.1.10:8848",
        "HWM_API_KEY": "hwm_xxx"
      }
    }
  }
}`}
        />
        <CodeBlock
          lang="bash"
          title="验证 MCP 服务"
          code={`'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{}}}' \\
  | python tools/hwm_mcp.py`}
        />
        <p>
          协议版本 <InlineCode>2024-11-05</InlineCode>；工具调用返回{" "}
          <InlineCode>{'content: [{ type: "text", text }]'}</InlineCode>，
          文本为「中文摘要 + JSON」的组合，便于模型直接阅读。
        </p>
      </DocSection>

      <DocSection
        id="versioning"
        title="版本与兼容"
        lead="Agent API（/api/v1）与监控端接口的兼容策略。"
      >
        <ul>
          <li><b>向后兼容</b>：新增字段、新增枚举值视为兼容变更，客户端应忽略未知字段。</li>
          <li><b>破坏性变更</b>：删除字段、改变类型/单位、改变认证方式会提升主版本（/api/v2）。</li>
          <li><b>被控端上报</b>：保留未知字段，缺失字段按 null 处理；服务端不因新增字段拒绝请求。</li>
          <li><b>弃用</b>：弃用接口先保留至少一个次版本，并在本文档与 OpenAPI 中标记。</li>
          <li><b>OpenAPI</b>：运行中的服务在 <InlineCode>/api/docs</InlineCode> 提供 Swagger UI，在 <InlineCode>/api/openapi.json</InlineCode> 提供机器可读定义。</li>
          <li><b>本文档</b>：手工维护，字段类型与枚举以实际实现为准；发现不一致请以接口返回与源码为准。</li>
        </ul>

        <div className="doc-h3">时间与时钟</div>
        <p>
          所有时间戳为服务端或被控端产生的 epoch 秒。被控端上报时间与服务端相差超过 300 秒时，服务端以自身时间为准落库；
          展示层按浏览器时区格式化。跨时区部署不需要额外配置。
        </p>

        <Callout tone="info" title="安全提醒">
          只读 API Key 应保存在服务端或调度器的密钥管理中，不要写入前端代码或公开仓库。
          需要轮换时，在管理端创建新密钥、切换调用方，再吊销旧密钥。
        </Callout>
      </DocSection>
    </>
  );
}
