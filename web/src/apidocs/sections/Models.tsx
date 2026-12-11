import { Callout, DocSection, FieldTable } from "../components";

export function ModelSections() {
  return (
    <>
      <DocSection
        id="model-host"
        title="数据模型 · HostSummary"
        lead="主机摘要，被总览、主机列表、WebSocket 与单机详情复用。所有容量单位为字节，速率单位为 B/s。"
      >
        <FieldTable
          rows={[
            { name: "id", type: "string", req: "—", desc: "32 位十六进制主机 ID。" },
            { name: "display_name", type: "string", req: "—", desc: "显示名。" },
            { name: "hostname", type: "string", req: "—", desc: "操作系统主机名。" },
            { name: "group", type: "string", req: "—", desc: "分组；未设置为空字符串。" },
            { name: "owner", type: "string", req: "—", desc: "负责人；未设置为空字符串。" },
            { name: "tags", type: "array<string>", req: "—", desc: "标签数组，可能为空。" },
            { name: "status", type: "string", req: "—", desc: "pending | approved | disabled。" },
            { name: "state", type: "string", req: "—", desc: "online | offline；由心跳与离线阈值推导。" },
            { name: "busy", type: "boolean", req: "—", desc: "CPU / GPU / 内存任一超过阈值。" },
            { name: "idle", type: "boolean", req: "—", desc: "在线、不繁忙、空闲窗口内无高负载，且 CPU ≤ 25%、GPU ≤ 10%、内存 ≤ 70%。" },
            { name: "last_busy_at", type: "integer | null", req: "—", desc: "最近一次达到繁忙阈值的时间；从未繁忙为 null。" },
            { name: "idle_for_sec", type: "integer | null", req: "—", desc: "距最近一次繁忙的秒数；从未繁忙为 null。" },
            { name: "peak_cpu", type: "number | null", req: "—", desc: "空闲窗口内 CPU 峰值占用，%；无样本为 null。" },
            { name: "peak_gpu", type: "number | null", req: "—", desc: "空闲窗口内 GPU 峰值利用率，%；无样本为 null。" },
            { name: "peak_mem", type: "number | null", req: "—", desc: "空闲窗口内内存峰值占用，%；无样本为 null。" },
            { name: "peak_mem_used", type: "integer | null", req: "—", desc: "空闲窗口内内存峰值已用量，字节。" },
            { name: "peak_window_min", type: "integer", req: "—", desc: "峰值统计窗口，分钟。" },
            { name: "peak_busy", type: "boolean", req: "—", desc: "窗口内峰值是否达到繁忙阈值。" },
            { name: "autorun", type: "object", req: "—", desc: "autorun 最近一次程序显存快照；未安装/未运行时 stale=true、top=null。GPU 资源板只在主机繁忙时展示 top。" },
            { name: "ip", type: "string", req: "—", desc: "局域网 IPv4。" },
            { name: "os", type: "string", req: "—", desc: "操作系统名称。" },
            { name: "agent_version", type: "string", req: "—", desc: "Agent 版本。" },
            { name: "last_seen", type: "integer", req: "—", desc: "最近心跳时间，epoch 秒。" },
            { name: "uptime", type: "integer", req: "—", desc: "系统运行时长，秒。" },
            { name: "cpu", type: "object", req: "—", desc: "{ model: string, cores: integer, threads: integer, percent: number|null, temp: number|null, freq_mhz: integer|null }。" },
            { name: "memory", type: "object", req: "—", desc: "{ total: integer, used: integer, percent: number|null, swap_total: integer, swap_used: integer }。" },
            { name: "gpus", type: "array<GpuMetric>", req: "—", desc: "包含集显；字段见 GpuMetric。" },
            { name: "gpu_util", type: "number | null", req: "—", desc: "所有 GPU 的最大利用率；无可用 GPU 为 null。" },
            { name: "gpu_mem_percent", type: "number | null", req: "—", desc: "显存最大占用，%。" },
            { name: "gpu_free_mem", type: "integer", req: "—", desc: "最大单卡可用显存，字节；无 GPU 为 0。" },
            { name: "disks", type: "array<DiskMetric>", req: "—", desc: "分区列表。" },
            { name: "disk_percent", type: "number", req: "—", desc: "所有分区中的最高占用，%。" },
            { name: "net", type: "object", req: "—", desc: "{ rx_bps: number, tx_bps: number }，B/s。" },
            { name: "process_count", type: "integer", req: "—", desc: "进程总数。" },
            { name: "top_process", type: "object | null", req: "—", desc: "{ name: string, cpu: number|null }；无进程快照为 null。" },
            { name: "spark", type: "object", req: "—", desc: "迷你趋势：{ cpu: number[], gpu: number[], mem: number[] }，最多 60 点。" }
          ]}
        />
        <div className="doc-h3">autorun</div>
        <FieldTable
          dense
          rows={[
            { name: "updated_at", type: "integer", req: "—", desc: "服务端接收 autorun 快照的时间。" },
            { name: "stale", type: "boolean", req: "—", desc: "超过 90 秒未更新为 true，此时不显示程序标签。" },
            { name: "top", type: "object | null", req: "—", desc: "显存最高的运行中程序；{ name, display_name, gpu_mem_mib, pid }。" },
            { name: "programs", type: "array<object>", req: "—", desc: "运行中程序列表；字段与 top 相同。" }
          ]}
        />
        <Callout tone="info" title="快照语义">
          HostSummary 是「台账 + 最新快照」的组合。离线主机保留最后一次快照，<code>state</code> 为 offline；
          <code>last_seen</code> 表示最后一次成功上报。
        </Callout>
      </DocSection>

      <DocSection
        id="model-gpu-disk"
        title="数据模型 · GPU 与磁盘"
        lead="GPU 与磁盘明细既出现在 HostSummary 中，也出现在单机详情的 latest 与 Agent API 候选里。"
      >
        <div className="doc-h3">GpuMetric</div>
        <FieldTable
          rows={[
            { name: "index", type: "integer", req: "—", desc: "GPU 序号，从 0 开始。" },
            { name: "name", type: "string", req: "—", desc: "显卡名称。" },
            { name: "vendor", type: "string | null", req: "—", desc: "nvidia | amd | intel。" },
            { name: "util", type: "number | null", req: "—", desc: "利用率，0–100；集显/未知驱动为 null。" },
            { name: "mem_used", type: "integer", req: "—", desc: "已用显存，字节。" },
            { name: "mem_total", type: "integer", req: "—", desc: "显存总量，字节。" },
            { name: "mem_percent", type: "number | null", req: "—", desc: "显存占用，%。" },
            { name: "temp", type: "number | null", req: "—", desc: "温度，℃。" },
            { name: "power_w", type: "number | null", req: "—", desc: "功耗，W。" },
            { name: "fan_percent", type: "number | null", req: "—", desc: "风扇转速，%。" },
            { name: "encoder", type: "number | null", req: "—", desc: "编码器利用率，%。" },
            { name: "decoder", type: "number | null", req: "—", desc: "解码器利用率，%。" },
            { name: "idle", type: "boolean", req: "—", desc: "当前利用率 ≤10%，且空闲窗口内未出现 >10% 的使用。" },
            { name: "last_active_at", type: "integer | null", req: "—", desc: "最近一次利用率 >10% 的时间；从未活跃为 null。" },
            { name: "idle_for_sec", type: "integer | null", req: "—", desc: "距最近一次活跃的秒数；从未活跃为 null。" },
            { name: "peak_util", type: "number | null", req: "—", desc: "空闲窗口内峰值利用率，%。" },
            { name: "peak_mem_used", type: "integer | null", req: "—", desc: "空闲窗口内峰值显存占用，字节。" },
            { name: "peak_mem_percent", type: "number | null", req: "—", desc: "空闲窗口内峰值显存占用，%。" },
            { name: "peak_temp", type: "number | null", req: "—", desc: "空闲窗口内峰值温度，℃。" }
          ]}
        />

        <div className="doc-h3">DiskMetric</div>
        <FieldTable
          rows={[
            { name: "device", type: "string", req: "—", desc: "盘符或设备名，例如 C:。" },
            { name: "mountpoint", type: "string", req: "—", desc: "挂载点。" },
            { name: "total", type: "integer", req: "—", desc: "分区容量，字节。" },
            { name: "used", type: "integer", req: "—", desc: "已用容量，字节。" },
            { name: "percent", type: "number | null", req: "—", desc: "占用百分比。" },
            { name: "read_bps", type: "number | null", req: "—", desc: "读取速率，B/s。" },
            { name: "write_bps", type: "number | null", req: "—", desc: "写入速率，B/s。" },
            { name: "fstype", type: "string | null", req: "—", desc: "文件系统。" }
          ]}
        />
      </DocSection>

      <DocSection
        id="model-process-event"
        title="数据模型 · 进程、事件与时序点"
        lead="进程与 GPU 进程只保留最近一次上报；事件与时序点用于历史展示。"
      >
        <div className="doc-h3">ProcessInfo</div>
        <FieldTable
          rows={[
            { name: "pid", type: "integer", req: "—", desc: "进程 ID。" },
            { name: "name", type: "string", req: "—", desc: "进程名。" },
            { name: "cpu", type: "number", req: "—", desc: "CPU 占用，%；可超过 100。" },
            { name: "mem", type: "integer", req: "—", desc: "RSS 内存，字节。" },
            { name: "user", type: "string | null", req: "—", desc: "运行用户。" },
            { name: "exe", type: "string | null", req: "—", desc: "可执行文件路径。" }
          ]}
        />

        <div className="doc-h3">GpuProcess</div>
        <FieldTable
          rows={[
            { name: "pid", type: "integer", req: "—", desc: "进程 ID。" },
            { name: "name", type: "string", req: "—", desc: "进程名。" },
            { name: "gpu_index", type: "integer", req: "—", desc: "GPU 序号。" },
            { name: "mem", type: "integer | null", req: "—", desc: "占用显存，字节；WDDM 下可能为 null。" }
          ]}
        />

        <div className="doc-h3">Event</div>
        <FieldTable
          rows={[
            { name: "id", type: "integer", req: "—", desc: "事件 ID。" },
            { name: "ts", type: "integer", req: "—", desc: "事件时间。" },
            { name: "host_id", type: "string | null", req: "—", desc: "关联主机；系统事件为 null。" },
            { name: "host_name", type: "string", req: "—", desc: "主机显示名；已删除为「系统」。" },
            { name: "level", type: "string", req: "—", desc: "info | warn | crit。" },
            { name: "kind", type: "string", req: "—", desc: "registered | approved | online | offline | busy | disabled | deleted。" },
            { name: "message", type: "string", req: "—", desc: "中文事件文案。" }
          ]}
        />

        <div className="doc-h3">SeriesPoint</div>
        <FieldTable
          rows={[
            { name: "ts", type: "integer", req: "—", desc: "聚合桶时间。" },
            { name: "cpu", type: "number", req: "—", desc: "CPU 平均，%。" },
            { name: "mem", type: "number", req: "—", desc: "内存平均，%。" },
            { name: "gpu", type: "number | null", req: "—", desc: "GPU 最大利用率。" },
            { name: "gpu_mem", type: "number | null", req: "—", desc: "显存最大占用。" },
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
      </DocSection>

      <DocSection
        id="model-settings"
        title="数据模型 · 设置、密钥与错误"
        lead="管理端设置、API Key、审计记录与统一错误结构。"
      >
        <div className="doc-h3">Settings</div>
        <FieldTable
          rows={[
            { name: "site_name", type: "string", req: "—", desc: "站点名称。" },
            { name: "report_interval_sec", type: "integer", req: "—", desc: "上报间隔，秒。" },
            { name: "offline_after_sec", type: "integer", req: "—", desc: "离线判定，秒。" },
            { name: "sample_interval_sec", type: "integer", req: "—", desc: "落库间隔，秒。" },
            { name: "retention_days", type: "integer", req: "—", desc: "保留天数。" },
            { name: "auto_approve", type: "boolean", req: "—", desc: "自动审批。" },
            { name: "require_enrollment_key", type: "boolean", req: "—", desc: "要求注册码。" },
            { name: "enrollment_key", type: "string", req: "—", desc: "注册码。" },
            { name: "cpu_busy_threshold", type: "integer", req: "—", desc: "CPU 繁忙阈值。" },
            { name: "gpu_busy_threshold", type: "integer", req: "—", desc: "GPU 繁忙阈值。" },
            { name: "mem_busy_threshold", type: "integer", req: "—", desc: "内存繁忙阈值。" },
            { name: "idle_window_min", type: "integer", req: "—", desc: "空闲窗口，分钟；连续该时长未达到繁忙阈值才判定为空闲。" },
            { name: "agent_api_enabled", type: "boolean", req: "—", desc: "Agent API 开关。" },
            { name: "default_range", type: "string", req: "—", desc: "默认范围。" },
            { name: "spark_points", type: "integer", req: "—", desc: "迷你趋势点数。" }
          ]}
        />

        <div className="doc-h3">ApiKey</div>
        <FieldTable
          rows={[
            { name: "id", type: "string", req: "—", desc: "密钥 ID。" },
            { name: "name", type: "string", req: "—", desc: "名称。" },
            { name: "prefix", type: "string", req: "—", desc: "前 12 位。" },
            { name: "created_at", type: "integer", req: "—", desc: "创建时间。" },
            { name: "last_used_at", type: "integer | null", req: "—", desc: "最后使用时间。" },
            { name: "enabled", type: "boolean", req: "—", desc: "是否启用。" }
          ]}
        />

        <div className="doc-h3">AuditLog</div>
        <FieldTable
          rows={[
            { name: "id", type: "integer", req: "—", desc: "自增 ID。" },
            { name: "ts", type: "integer", req: "—", desc: "时间。" },
            { name: "actor", type: "string", req: "—", desc: "操作者。" },
            { name: "action", type: "string", req: "—", desc: "动作。" },
            { name: "target", type: "string", req: "—", desc: "对象。" },
            { name: "detail", type: "string", req: "—", desc: "详情。" }
          ]}
        />

        <div className="doc-h3">Error</div>
        <FieldTable
          rows={[
            { name: "error.code", type: "string", req: "—", desc: "机器可读错误码。" },
            { name: "error.message", type: "string", req: "—", desc: "中文说明。" }
          ]}
        />
      </DocSection>
    </>
  );
}
