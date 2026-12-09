import { Callout, CodeBlock, DocSection, Endpoint, FieldTable } from "../components";

export function AgentApiSections() {
  return (
    <>
      <DocSection
        id="v1-meta"
        title="Agent API · 能力清单"
        lead="面向脚本与 AI Agent 的稳定只读接口（/api/v1）。所有请求需要 X-Api-Key；meta 返回工具描述，便于 LLM 自行发现能力。"
      >
        <Endpoint method="GET" path="/api/v1/meta" auth="X-Api-Key" summary="返回服务地址、认证方式、使用说明与工具清单。">
          <FieldTable
            rows={[
              { name: "name", type: "string", req: "—", desc: "固定为 Host Monitor Agent API。" },
              { name: "version", type: "string", req: "—", desc: "服务版本，例如 1.0.0。" },
              { name: "base_url", type: "string", req: "—", desc: "当前请求的服务根地址。" },
              { name: "auth", type: "string", req: "—", desc: "认证方式说明。" },
              { name: "usage", type: "string", req: "—", desc: "典型工作流提示。" },
              { name: "tools", type: "array<object>", req: "—", desc: "每项 { name, method, path, description, params[] }。" }
            ]}
          />
          <CodeBlock
            lang="bash"
            title="示例"
            code={`curl -H "X-Api-Key: $HWM_API_KEY" \\
  http://192.168.1.10:8848/api/v1/meta | jq '.tools[].name'`}
          />
        </Endpoint>
      </DocSection>

      <DocSection
        id="v1-overview"
        title="Agent API · 集群概览"
        lead="面向 Agent 的精简总览：统计口径 + 每台在线/离线主机的关键负载与 GPU 摘要。"
      >
        <Endpoint method="GET" path="/api/v1/fleet/overview" auth="X-Api-Key" summary="返回统计与精简主机列表。">
          <FieldTable
            rows={[
              { name: "generated_at", type: "integer", req: "—", desc: "生成时间。" },
              { name: "stats", type: "object", req: "—", desc: "与 /api/overview 的 stats 一致。" },
              { name: "hosts", type: "array<SlimHost>", req: "—", desc: "精简主机列表，字段见下表。" }
            ]}
          />
          <div className="doc-h3">SlimHost</div>
          <FieldTable
            dense
            rows={[
              { name: "id", type: "string", req: "—", desc: "主机 ID。" },
              { name: "display_name", type: "string", req: "—", desc: "显示名。" },
              { name: "hostname", type: "string", req: "—", desc: "操作系统主机名。" },
              { name: "group", type: "string", req: "—", desc: "分组。" },
              { name: "owner", type: "string", req: "—", desc: "负责人。" },
              { name: "tags", type: "array<string>", req: "—", desc: "标签。" },
              { name: "state", type: "string", req: "—", desc: "online | offline。" },
              { name: "busy", type: "boolean", req: "—", desc: "是否繁忙。" },
              { name: "idle", type: "boolean", req: "—", desc: "是否空闲。" },
              { name: "cpu_percent", type: "number | null", req: "—", desc: "CPU 占用，%。" },
              { name: "mem_percent", type: "number | null", req: "—", desc: "内存占用，%。" },
              { name: "mem_total", type: "integer", req: "—", desc: "内存总量，字节。" },
              { name: "gpu_util", type: "number | null", req: "—", desc: "GPU 最大利用率，%。" },
              { name: "gpu_free_mem", type: "integer", req: "—", desc: "可用显存，字节；无 GPU 为 0。" },
              { name: "gpu_count", type: "integer", req: "—", desc: "GPU 数量（含集显）。" },
              { name: "gpu_mem_percent", type: "number | null", req: "—", desc: "显存占用，%。" },
              { name: "uptime", type: "integer", req: "—", desc: "运行时长，秒。" },
              { name: "last_seen", type: "integer", req: "—", desc: "最近心跳，epoch 秒。" },
              { name: "ip", type: "string", req: "—", desc: "局域网 IP。" },
              { name: "gpus", type: "array<GpuMetric>", req: "—", desc: "GPU 明细，含集显。" }
            ]}
          />
        </Endpoint>
      </DocSection>

      <DocSection
        id="v1-hosts"
        title="Agent API · 主机列表"
        lead="按在线状态、分组、标签过滤，返回精简主机与总数。"
      >
        <Endpoint method="GET" path="/api/v1/fleet/hosts" auth="X-Api-Key" summary="列出主机及最新指标。">
          <div className="doc-h3">查询参数</div>
          <FieldTable
            rows={[
              { name: "status", type: "string", req: "可选", desc: "approved（默认）| online | offline。" },
              { name: "group", type: "string", req: "可选", desc: "分组精确匹配。" },
              { name: "tag", type: "string", req: "可选", desc: "标签精确匹配。" }
            ]}
          />
          <FieldTable
            dense
            rows={[
              { name: "generated_at", type: "integer", req: "—", desc: "生成时间。" },
              { name: "count", type: "integer", req: "—", desc: "返回主机数。" },
              { name: "hosts", type: "array<SlimHost>", req: "—", desc: "主机列表。" }
            ]}
          />
        </Endpoint>
      </DocSection>

      <DocSection
        id="v1-idle"
        title="Agent API · 空闲 GPU 查询"
        lead="给调度器与 AI Agent 的核心接口：按空闲程度排序返回可下发任务的主机与 GPU，并附判定理由。"
      >
        <Endpoint method="GET" path="/api/v1/fleet/idle" auth="X-Api-Key" summary="返回空闲候选主机与 GPU 评分。">
          <div className="doc-h3">查询参数</div>
          <FieldTable
            rows={[
              { name: "require_gpu", type: "boolean", req: "可选", desc: "是否必须有 GPU，默认 true。" },
              { name: "min_free_gpu_mb", type: "integer", req: "可选", desc: "所需最小可用显存，MB，默认 2048，范围 0–262144。" },
              { name: "max_gpu_util", type: "number", req: "可选", desc: "允许的最大 GPU 利用率，%，默认 20。" },
              { name: "max_cpu", type: "number", req: "可选", desc: "允许的最大 CPU 占用，%，默认 80。" },
              { name: "max_mem_pct", type: "number", req: "可选", desc: "允许的最大内存占用，%，默认 85。" },
              { name: "group", type: "string", req: "可选", desc: "限定分组。" },
              { name: "tag", type: "string", req: "可选", desc: "限定标签。" },
              { name: "limit", type: "integer", req: "可选", desc: "返回候选数，默认 5，最大 50。" }
            ]}
          />

          <div className="doc-h3">响应 200</div>
          <FieldTable
            dense
            rows={[
              { name: "generated_at", type: "integer", req: "—", desc: "生成时间。" },
              { name: "criteria", type: "object", req: "—", desc: "实际生效的筛选条件、limit 与 idle_window_min。" },
              { name: "candidates", type: "array<Candidate>", req: "—", desc: "按 score 降序的候选。" },
              { name: "rejected", type: "integer", req: "—", desc: "因不满足条件被跳过的在线主机数。" }
            ]}
          />

          <div className="doc-h3">Candidate</div>
          <FieldTable
            dense
            rows={[
              { name: "host_id", type: "string", req: "—", desc: "主机 ID。" },
              { name: "display_name", type: "string", req: "—", desc: "显示名。" },
              { name: "group", type: "string", req: "—", desc: "分组。" },
              { name: "state", type: "string", req: "—", desc: "online。" },
              { name: "score", type: "number", req: "—", desc: "0–1，越大越空闲；保留两位小数。" },
              { name: "cpu_percent", type: "number", req: "—", desc: "CPU 占用，%。" },
              { name: "mem_percent", type: "number", req: "—", desc: "内存占用，%。" },
              { name: "gpus", type: "array<object>", req: "—", desc: "每张卡 { index, name, util, mem_used, mem_total, free_mem, temp }；只含有 util 的卡。" },
              { name: "reasons", type: "array<string>", req: "—", desc: "人类可读的判定理由，例如「GPU0 利用率 4%」「可用显存 45.1 GB」。" }
            ]}
          />

          <div className="doc-h3">评分公式</div>
          <CodeBlock
            lang="text"
            title="score"
            code={`score = 0.45 × (1 − GPU 利用率/100)
      + 0.35 × (可用显存 / 总显存)
      + 0.10 × (1 − CPU 占用/100)
      + 0.10 × (1 − 内存占用/100)`}
          />

          <CodeBlock
            lang="bash"
            title="示例：找一台空闲 GPU"
            code={`curl -H "X-Api-Key: $HWM_API_KEY" \\
  "http://192.168.1.10:8848/api/v1/fleet/idle?min_free_gpu_mb=8192&max_gpu_util=15&limit=3"`}
          />
          <CodeBlock
            lang="json"
            title="响应片段"
            code={`{
  "generated_at": 1796800000,
  "criteria": { "require_gpu": true, "min_free_gpu_mb": 8192, "max_gpu_util": 15, "max_cpu": 80, "max_mem_pct": 85, "group": null, "tag": null, "limit": 3, "idle_window_min": 30 },
  "candidates": [
    {
      "host_id": "fdca9cd5dbab428cbb4c9ef2efed525d",
      "display_name": "TRAIN-02",
      "group": "算法组",
      "state": "online",
      "score": 0.93,
      "cpu_percent": 6.9,
      "mem_percent": 22.2,
      "gpus": [
        { "index": 0, "name": "NVIDIA RTX A6000", "util": 4, "mem_used": 2147483648, "mem_total": 51539607552, "free_mem": 48412516352, "temp": 35 }
      ],
      "reasons": ["GPU0 利用率 4%", "可用显存 45.1 GB", "CPU 负载 7%", "内存占用 22%"]
    }
  ],
  "rejected": 2
}`}
          />

          <Callout tone="warn" title="使用注意">
            <ul>
              <li>候选主机还会排除空闲窗口内出现过繁忙的主机；窗口由管理端「空闲窗口」配置（默认 30 分钟）。</li>
              <li>只统计有 <code>util</code> 的 GPU（通常为 NVIDIA 独显），集显不会被当作 0% 空闲卡。</li>
              <li>结果是瞬时快照，查询后目标可能立即被占用；关键任务请在调度侧做抢占/重试。</li>
              <li><code>online</code> 仅代表 30 秒内有心跳，不代表许可证、共享存储等业务条件可用。</li>
              <li>需要长期独占时，请在调度系统中登记占用，而不是只依赖监控。</li>
            </ul>
          </Callout>
        </Endpoint>
      </DocSection>

      <DocSection
        id="v1-host-detail"
        title="Agent API · 单机详情与时序"
        lead="复核候选主机、读取进程或查看趋势。响应结构与监控端接口一致，但主机部分使用 SlimHost。"
      >
        <Endpoint method="GET" path="/api/v1/hosts/{id}" auth="X-Api-Key" summary="返回主机摘要、最新指标、进程与 GPU 进程。">
          <FieldTable
            dense
            rows={[
              { name: "host", type: "SlimHost", req: "—", desc: "精简主机。" },
              { name: "latest", type: "LatestMetrics", req: "—", desc: "最新原始指标。" },
              { name: "processes", type: "array<ProcessInfo>", req: "—", desc: "进程快照。" },
              { name: "gpu_processes", type: "array<GpuProcess>", req: "—", desc: "GPU 进程快照。" }
            ]}
          />
        </Endpoint>

        <Endpoint method="GET" path="/api/v1/hosts/{id}/series" auth="X-Api-Key" summary="单机时序，range 取值 1h / 6h / 24h / 7d。">
          <div className="doc-h3">查询参数</div>
          <FieldTable
            dense
            rows={[{ name: "range", type: "string", req: "可选", desc: "1h（默认）| 6h | 24h | 7d。" }]}
          />
          <p>响应结构见「监控端 · 单机时序」的 SeriesPoint。</p>
        </Endpoint>

        <Endpoint method="GET" path="/api/v1/hosts/{id}/processes" auth="X-Api-Key" summary="单机进程快照。">
          <FieldTable
            dense
            rows={[
              { name: "limit", type: "integer", req: "可选", desc: "默认 20，最大 200。" },
              { name: "sort", type: "string", req: "可选", desc: "cpu（默认）| mem。" }
            ]}
          />
        </Endpoint>

        <Endpoint method="GET" path="/api/v1/health" auth="X-Api-Key" summary="Agent API 自身健康检查。">
          <FieldTable
            dense
            rows={[
              { name: "ok", type: "boolean", req: "—", desc: "恒为 true。" },
              { name: "time", type: "integer", req: "—", desc: "服务端时间。" },
              { name: "version", type: "string", req: "—", desc: "服务版本。" }
            ]}
          />
        </Endpoint>
      </DocSection>
    </>
  );
}
