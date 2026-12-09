import { Callout, CodeBlock, DocSection, Endpoint, FieldTable } from "../components";

export function MonitoringSections() {
  return (
    <>
      <DocSection
        id="api-overview"
        title="监控端 · 总览"
        lead="首屏聚合接口，一次返回统计口径、全部已审批主机的最新快照、最近事件与前端展示所需的设置。WebSocket 初始帧与它结构一致。"
      >
        <Endpoint method="GET" path="/api/overview" auth="匿名" summary="返回整队统计、主机列表、事件与展示设置。">
          <FieldTable
            rows={[
              { name: "generated_at", type: "integer", req: "—", desc: "服务端生成时间，epoch 秒。" },
              { name: "site_name", type: "string", req: "—", desc: "站点名称，来自管理端设置。" },
              { name: "stats", type: "object", req: "—", desc: "统计对象，见下表。" },
              { name: "hosts", type: "array<HostSummary>", req: "—", desc: "已审批主机列表；包含在线与离线，不含 pending/disabled。字段见 HostSummary。" },
              { name: "events", type: "array<Event>", req: "—", desc: "最近 12 条事件。" },
              { name: "settings", type: "object", req: "—", desc: "前端展示用设置子集，见下表。" }
            ]}
          />

          <div className="doc-h3">stats</div>
          <FieldTable
            dense
            rows={[
              { name: "total", type: "integer", req: "—", desc: "已审批主机总数。" },
              { name: "online", type: "integer", req: "—", desc: "在线主机数（30 秒内有心跳，可配置）。" },
              { name: "busy", type: "integer", req: "—", desc: "繁忙主机数（CPU/GPU/内存任一超阈值）。" },
              { name: "idle", type: "integer", req: "—", desc: "空闲主机数：在线、不繁忙、CPU ≤ 25%、GPU ≤ 10%、内存 ≤ 70%。" },
              { name: "offline", type: "integer", req: "—", desc: "离线主机数。" },
              { name: "pending", type: "integer", req: "—", desc: "待审批主机数（不在 hosts 列表中）。" },
              { name: "gpu_total", type: "integer", req: "—", desc: "在线主机中可上报利用率的 GPU 总数（集显不计）。" },
              { name: "gpu_idle", type: "integer", req: "—", desc: "利用率 ≤ 10% 的 GPU 数。" },
              { name: "gpu_util_avg", type: "number | null", req: "—", desc: "GPU 平均利用率，无 GPU 时为 null。" },
              { name: "cpu_avg", type: "number | null", req: "—", desc: "在线主机 CPU 平均占用。" },
              { name: "gpu_avg", type: "number | null", req: "—", desc: "与 gpu_util_avg 同值，保留兼容。" },
              { name: "mem_used", type: "integer", req: "—", desc: "全部已审批主机内存已用合计，字节。" },
              { name: "mem_total", type: "integer", req: "—", desc: "全部已审批主机内存总量合计，字节。" }
            ]}
          />

          <div className="doc-h3">settings</div>
          <FieldTable
            dense
            rows={[
              { name: "report_interval_sec", type: "integer", req: "—", desc: "上报间隔。" },
              { name: "offline_after_sec", type: "integer", req: "—", desc: "离线判定秒数。" },
              { name: "default_range", type: "string", req: "—", desc: "默认时序范围：1h / 6h / 24h / 7d。" },
              { name: "cpu_busy_threshold", type: "number", req: "—", desc: "CPU 繁忙阈值，%。" },
              { name: "gpu_busy_threshold", type: "number", req: "—", desc: "GPU 繁忙阈值，%。" },
              { name: "mem_busy_threshold", type: "number", req: "—", desc: "内存繁忙阈值，%。" }
            ]}
          />

          <CodeBlock
            lang="bash"
            title="示例"
            code={`curl "http://192.168.1.10:8848/api/overview" | jq '.stats, .hosts[0] | {display_name, state, cpu_percent: .cpu.percent}'`}
          />
        </Endpoint>
      </DocSection>

      <DocSection
        id="api-hosts"
        title="监控端 · 主机列表"
        lead="按状态、分组、关键字筛选主机，并在服务端排序。返回结构与总览中的 HostSummary 一致。"
      >
        <Endpoint method="GET" path="/api/hosts" auth="匿名" summary="返回已审批主机的精简列表与迷你趋势。">
          <div className="doc-h3">查询参数</div>
          <FieldTable
            rows={[
              { name: "status", type: "string", req: "可选", desc: "approved（默认）| pending | disabled | all；监控端通常只用 approved。" },
              { name: "group", type: "string", req: "可选", desc: "按分组精确匹配。" },
              { name: "q", type: "string", req: "可选", desc: "关键字，匹配显示名、主机名、分组、负责人、标签与 IP。" },
              { name: "sort", type: "string", req: "可选", desc: "name（默认）| cpu | gpu | mem | state。" },
              { name: "order", type: "string", req: "可选", desc: "asc（默认）| desc。" }
            ]}
          />
          <div className="doc-h3">响应 200</div>
          <FieldTable
            dense
            rows={[
              { name: "hosts", type: "array<HostSummary>", req: "—", desc: "主机列表；字段见 HostSummary。" },
              { name: "generated_at", type: "integer", req: "—", desc: "生成时间。" }
            ]}
          />
        </Endpoint>
      </DocSection>

      <DocSection
        id="api-host-detail"
        title="监控端 · 单机详情"
        lead="返回主机台账、最新完整指标、Top 进程与 GPU 进程。用于单机详情页。"
      >
        <Endpoint method="GET" path="/api/hosts/{id}" auth="匿名" summary="按主机 ID 获取完整快照。">
          <FieldTable
            rows={[
              { name: "id", type: "string", req: "必填", desc: "路径参数，32 位十六进制主机 ID。" }
            ]}
          />
          <div className="doc-h3">响应 200</div>
          <FieldTable
            rows={[
              { name: "host", type: "object", req: "—", desc: "HostSummary 的全部字段，另含 arch、boot_time、macs、created_at、approved_at、note、address、agent_version。" },
              { name: "summary", type: "HostSummary", req: "—", desc: "与 host 中聚合字段一致，供兼容使用。" },
              { name: "latest", type: "LatestMetrics", req: "—", desc: "最近一次上报的原始指标，含 ts。" },
              { name: "processes", type: "array<ProcessInfo>", req: "—", desc: "最近一次进程快照，最多 40 条。" },
              { name: "gpu_processes", type: "array<GpuProcess>", req: "—", desc: "最近一次 GPU 进程快照。" }
            ]}
          />

          <div className="doc-h3">latest</div>
          <FieldTable
            dense
            rows={[
              { name: "ts", type: "integer", req: "—", desc: "采集时间，epoch 秒。" },
              { name: "cpu", type: "object", req: "—", desc: "{ percent, per_core[], freq_mhz, temp_c }。" },
              { name: "memory", type: "object", req: "—", desc: "{ total, used, available, percent, swap_total, swap_used }。" },
              { name: "gpus", type: "array<GpuMetric>", req: "—", desc: "GPU 明细，含集显。" },
              { name: "disks", type: "array<DiskMetric>", req: "—", desc: "分区明细与读写速率。" },
              { name: "disk_io", type: "object", req: "—", desc: "{ read_bps, write_bps }，全系统吞吐。" },
              { name: "network", type: "object", req: "—", desc: "{ rx_bps, tx_bps, interfaces[] }。" },
              { name: "system", type: "object", req: "—", desc: "{ uptime, process_count, thread_count, boot_time }。" }
            ]}
          />
          <Callout tone="info" title="离线主机">
            离线主机仍返回最后一次快照，<code>last_seen</code> 与 <code>latest.ts</code> 会保留；前端以 <code>state=offline</code> 区分，不把旧数据当作实时值。
          </Callout>
        </Endpoint>
      </DocSection>

      <DocSection
        id="api-series"
        title="监控端 · 单机时序"
        lead="按时间范围读取降采样后的样本。每个点是一段时间的均值，用于折线图。"
      >
        <Endpoint method="GET" path="/api/hosts/{id}/series" auth="匿名" summary="返回单台主机的时序点。">
          <div className="doc-h3">查询参数</div>
          <FieldTable
            rows={[
              { name: "range", type: "string", req: "可选", desc: "1h（默认）| 6h | 24h | 7d。" }
            ]}
          />
          <div className="doc-h3">响应 200</div>
          <FieldTable
            dense
            rows={[
              { name: "host_id", type: "string", req: "—", desc: "主机 ID。" },
              { name: "range", type: "string", req: "—", desc: "实际范围。" },
              { name: "step", type: "integer", req: "—", desc: "聚合步长，秒：1h=15、6h=60、24h=300、7d=1800。" },
              { name: "points", type: "array<SeriesPoint>", req: "—", desc: "按时间升序的样本点。" }
            ]}
          />
          <div className="doc-h3">SeriesPoint</div>
          <FieldTable
            dense
            rows={[
              { name: "ts", type: "integer", req: "—", desc: "聚合桶时间，epoch 秒。" },
              { name: "cpu", type: "number", req: "—", desc: "CPU 平均占用，%。" },
              { name: "mem", type: "number", req: "—", desc: "内存占用，%。" },
              { name: "gpu", type: "number | null", req: "—", desc: "GPU 利用率最大值；无 GPU 为 null。" },
              { name: "gpu_mem", type: "number | null", req: "—", desc: "显存占用最大值，%。" },
              { name: "net_rx", type: "number", req: "—", desc: "入站速率，B/s。" },
              { name: "net_tx", type: "number", req: "—", desc: "出站速率，B/s。" },
              { name: "disk_read", type: "number", req: "—", desc: "磁盘读取，B/s。" },
              { name: "disk_write", type: "number", req: "—", desc: "磁盘写入，B/s。" },
              { name: "temp", type: "number | null", req: "—", desc: "CPU 温度，℃。" },
              { name: "gpu_temp", type: "number | null", req: "—", desc: "GPU 温度，℃。" },
              { name: "mem_used", type: "integer", req: "—", desc: "内存已用，字节。" },
              { name: "mem_total", type: "integer", req: "—", desc: "内存总量，字节。" }
            ]}
          />
        </Endpoint>
      </DocSection>

      <DocSection
        id="api-fleet-series"
        title="监控端 · 整队时序"
        lead="一次返回多台主机的同一指标，用于总览多线图。"
      >
        <Endpoint method="GET" path="/api/fleet/series" auth="匿名" summary="返回多主机折线数据。">
          <div className="doc-h3">查询参数</div>
          <FieldTable
            rows={[
              { name: "range", type: "string", req: "可选", desc: "1h（默认）| 6h | 24h | 7d。" },
              { name: "metric", type: "string", req: "可选", desc: "cpu（默认）| gpu | mem | net；net 为 rx + tx 合计，B/s。" },
              { name: "host_ids", type: "string", req: "可选", desc: "逗号分隔的主机 ID；省略表示全部已审批主机。" }
            ]}
          />
          <div className="doc-h3">响应 200</div>
          <FieldTable
            dense
            rows={[
              { name: "range", type: "string", req: "—", desc: "实际范围。" },
              { name: "step", type: "integer", req: "—", desc: "聚合步长，秒。" },
              { name: "metric", type: "string", req: "—", desc: "实际指标。" },
              { name: "series", type: "array<object>", req: "—", desc: "每项 { host_id, name, points: [[ts, value], ...] }。" }
            ]}
          />
          <Callout tone="info" title="空值">
            GPU 指标对没有显卡的样本会跳过，因此 series 长度可能小于主机数；前端按 host_id 对齐即可。
          </Callout>
        </Endpoint>
      </DocSection>

      <DocSection
        id="api-processes"
        title="监控端 · 进程与内存构成"
        lead="进程数据来自最近一次上报快照（最多 40 条），不会为历史时刻单独保留。"
      >
        <Endpoint method="GET" path="/api/hosts/{id}/processes" auth="匿名" summary="返回进程明细与按名称聚合。">
          <div className="doc-h3">查询参数</div>
          <FieldTable
            rows={[
              { name: "limit", type: "integer", req: "可选", desc: "返回条数，默认 20，最大 200。" },
              { name: "sort", type: "string", req: "可选", desc: "cpu（默认）| mem。" },
              { name: "group", type: "string", req: "可选", desc: "process（默认）| name；当前返回值同时包含两者。" }
            ]}
          />
          <div className="doc-h3">响应 200</div>
          <FieldTable
            dense
            rows={[
              { name: "ts", type: "integer | null", req: "—", desc: "快照时间；无数据时 null。" },
              { name: "processes", type: "array<ProcessInfo>", req: "—", desc: "进程明细。" },
              { name: "by_name", type: "array<object>", req: "—", desc: "按名称聚合：{ name, cpu, mem, instances }。" }
            ]}
          />
        </Endpoint>

        <Endpoint method="GET" path="/api/hosts/{id}/memory-breakdown" auth="匿名" summary="按进程名聚合内存，并补上系统与缓存，用于环形图。">
          <FieldTable
            rows={[
              { name: "ts", type: "integer | null", req: "—", desc: "快照时间。" },
              { name: "total", type: "integer", req: "—", desc: "物理内存总量，字节。" },
              { name: "system", type: "integer", req: "—", desc: "总内存减去各进程 RSS 之和，近似系统/缓存/共享占用。" },
              { name: "items", type: "array<object>", req: "—", desc: "每项 { name, mem, percent, instances }；前 9 个应用 + 其他进程 + 系统与缓存。" }
            ]}
          />
        </Endpoint>
      </DocSection>

      <DocSection
        id="api-events"
        title="监控端 · 事件"
        lead="主机上线/离线、进入高负载、登记、审批、禁用与删除等事件。"
      >
        <Endpoint method="GET" path="/api/events" auth="匿名" summary="按时间倒序返回事件。">
          <div className="doc-h3">查询参数</div>
          <FieldTable
            rows={[
              { name: "limit", type: "integer", req: "可选", desc: "默认 30，最大 200。" },
              { name: "host_id", type: "string", req: "可选", desc: "只返回指定主机的事件。" }
            ]}
          />
          <div className="doc-h3">响应 200</div>
          <FieldTable
            dense
            rows={[
              { name: "events[].id", type: "integer", req: "—", desc: "自增事件 ID。" },
              { name: "events[].ts", type: "integer", req: "—", desc: "事件时间，epoch 秒。" },
              { name: "events[].host_id", type: "string | null", req: "—", desc: "关联主机；系统事件为 null。" },
              { name: "events[].host_name", type: "string", req: "—", desc: "主机显示名；已删除主机显示「系统」。" },
              { name: "events[].level", type: "string", req: "—", desc: "info | warn | crit。" },
              { name: "events[].kind", type: "string", req: "—", desc: "registered | approved | online | offline | busy | disabled | deleted。" },
              { name: "events[].message", type: "string", req: "—", desc: "中文事件文案。" }
            ]}
          />
        </Endpoint>
      </DocSection>

      <DocSection
        id="api-websocket"
        title="监控端 · WebSocket"
        lead="监控总览使用 WebSocket 接收实时快照。连接建立后立即发送首帧，之后每 3 秒推送一次；无客户端鉴权，仅限可信局域网。"
      >
        <Endpoint method="WS" path="/ws/live" auth="匿名" summary="实时快照推送。">
          <div className="doc-h3">帧结构</div>
          <FieldTable
            dense
            rows={[
              { name: "type", type: "string", req: "—", desc: "固定为 snapshot。" },
              { name: "generated_at", type: "integer", req: "—", desc: "生成时间。" },
              { name: "site_name", type: "string", req: "—", desc: "站点名称。" },
              { name: "stats", type: "object", req: "—", desc: "与 /api/overview 的 stats 完全一致。" },
              { name: "hosts", type: "array<HostSummary>", req: "—", desc: "全部已审批主机。" },
              { name: "events", type: "array<Event>", req: "—", desc: "最近事件。" },
              { name: "settings", type: "object", req: "—", desc: "展示设置子集。" }
            ]}
          />
          <CodeBlock
            lang="javascript"
            title="浏览器示例"
            code={`const ws = new WebSocket("ws://192.168.1.10:8848/ws/live");
ws.onmessage = (event) => {
  const frame = JSON.parse(event.data);
  if (frame.type === "snapshot") {
    console.log(frame.stats.online, frame.hosts.length);
  }
};
ws.onclose = () => setTimeout(() => location.reload(), 2000);`}
          />
          <Callout tone="info" title="3 秒推送 ≠ 3 秒采集">
            被控端按管理端的「上报间隔」（默认 5 秒）上报数据；WebSocket 只是每 3 秒把服务端内存中的最新快照
            重新推给页面。因此页面刷新节拍是 3 秒，但同一台主机的数据最多每 5 秒变化一次，连续收到相同数值属于正常现象。
            页面底部的「上报间隔 / 界面推送」会分别显示两个值。
          </Callout>
          <Callout tone="info" title="断线与重连">
            服务端每 3 秒推送一次；客户端断线后建议以 1→10 秒指数退避重连，并在断线期间回退到
            <code>GET /api/overview</code> 轮询（建议 10–15 秒）。
          </Callout>
        </Endpoint>
      </DocSection>
    </>
  );
}
