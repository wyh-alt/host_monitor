import { Callout, CodeBlock, DocSection, Endpoint, FieldTable } from "../components";

export function AgentSections() {
  return (
    <>
      <DocSection
        id="agent-register"
        title="被控端 · 注册"
        lead="安装后首次运行时调用。服务端根据 hostname 判重；自动审批开启时立即返回 approved，否则返回 pending，数据在审批前不入库。"
      >
        <Endpoint
          method="POST"
          path="/api/agent/register"
          auth="无（可选注册码）"
          summary="登记一台被控主机，返回主机 ID 与一次性 Agent Token。"
        >
          <div className="doc-h3">请求体</div>
          <FieldTable
            rows={[
              { name: "agent_version", type: "string", req: "可选", desc: "Agent 版本号，例如 1.0.0；服务端截断为 20 字符。" },
              { name: "enrollment_key", type: "string", req: "可选", desc: "服务端开启「要求注册码」时必填，需与设置中的注册码一致。" },
              { name: "display_name", type: "string", req: "可选", desc: "主机显示名，默认使用 hostname；最长 64 字符。" },
              { name: "group", type: "string", req: "可选", desc: "分组，例如「渲染组」；最长 40 字符。" },
              { name: "owner", type: "string", req: "可选", desc: "负责人；最长 40 字符。" },
              { name: "note", type: "string", req: "可选", desc: "备注；最长 200 字符。" },
              { name: "host", type: "object", req: "必填", desc: "主机硬件信息，字段见下表。" }
            ]}
          />

          <div className="doc-h3">host 对象</div>
          <FieldTable
            rows={[
              { name: "hostname", type: "string", req: "必填", desc: "操作系统主机名，判重依据；最长 64 字符。" },
              { name: "os", type: "string", req: "可选", desc: "操作系统名称，例如 Windows 11 专业版、Ubuntu 24.04 LTS。" },
              { name: "os_version", type: "string", req: "可选", desc: "系统版本或内核版本。" },
              { name: "arch", type: "string", req: "可选", desc: "架构，例如 AMD64、x86_64。" },
              { name: "cpu_model", type: "string", req: "可选", desc: "CPU 型号，最长 120 字符。" },
              { name: "cpu_cores", type: "integer", req: "可选", desc: "物理核心数。" },
              { name: "cpu_threads", type: "integer", req: "可选", desc: "逻辑线程数。" },
              { name: "mem_total", type: "integer", req: "可选", desc: "物理内存总量，单位字节。" },
              { name: "boot_time", type: "integer", req: "可选", desc: "开机时间，Unix epoch 秒。" },
              { name: "ip", type: "string", req: "可选", desc: "被控端自报的局域网 IPv4，优先于连接来源地址；自报为 127.0.0.1 时才回退到来源地址。" },
              { name: "macs", type: "array<string>", req: "可选", desc: "非回环网卡的 MAC 地址列表。" },
              { name: "gpus", type: "array<GpuInfo>", req: "可选", desc: "GPU 列表；字段见 GpuInfo。" },
              { name: "disks", type: "array<DiskInfo>", req: "可选", desc: "分区列表；字段见 DiskInfo。" }
            ]}
          />

          <div className="doc-h3">GpuInfo</div>
          <FieldTable
            dense
            rows={[
              { name: "index", type: "integer", req: "必填", desc: "GPU 序号，从 0 开始。" },
              { name: "name", type: "string", req: "必填", desc: "显卡名称，例如 NVIDIA GeForce RTX 4090。" },
              { name: "memory_total", type: "integer", req: "可选", desc: "显存总量，单位字节。" },
              { name: "vendor", type: "string", req: "可选", desc: "nvidia / amd / intel。" }
            ]}
          />

          <div className="doc-h3">DiskInfo</div>
          <FieldTable
            dense
            rows={[
              { name: "device", type: "string", req: "必填", desc: "盘符或设备名，例如 C:、/dev/sda1。" },
              { name: "mountpoint", type: "string", req: "可选", desc: "挂载点，例如 C:\\、/。" },
              { name: "total", type: "integer", req: "可选", desc: "分区总容量，字节。" },
              { name: "fstype", type: "string", req: "可选", desc: "文件系统，例如 NTFS、ext4。" }
            ]}
          />

          <div className="doc-h3">响应 201</div>
          <FieldTable
            rows={[
              { name: "agent_id", type: "string", req: "—", desc: "32 位十六进制主机 ID。" },
              { name: "agent_token", type: "string", req: "—", desc: "64 位十六进制令牌，仅本次返回。" },
              { name: "status", type: "pending|approved", req: "—", desc: "服务端自动审批结果。" },
              { name: "server_time", type: "integer", req: "—", desc: "服务端当前时间，epoch 秒。" },
              { name: "report_interval", type: "integer", req: "—", desc: "建议上报间隔，单位秒，默认 5。" },
              { name: "message", type: "string", req: "—", desc: "中文提示。" }
            ]}
          />

          <CodeBlock
            lang="json"
            title="请求示例"
            code={`{
  "agent_version": "1.0.0",
  "display_name": "RENDER-01",
  "group": "渲染组",
  "owner": "张工",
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
    "gpus": [
      { "index": 0, "name": "NVIDIA GeForce RTX 4090", "memory_total": 25769803776, "vendor": "nvidia" }
    ],
    "disks": [
      { "device": "C:", "mountpoint": "C:\\\\", "total": 1024209543168, "fstype": "NTFS" }
    ]
  }
}`}
          />
          <CodeBlock
            lang="json"
            title="响应示例"
            code={`{
  "agent_id": "9f1c4b7e2a0d4f8c9b3e6a1d5c7f0b2e",
  "agent_token": "6a1f...64 位十六进制...",
  "status": "approved",
  "server_time": 1796800000,
  "report_interval": 5,
  "message": "主机已登记"
}`}
          />

          <Callout tone="info" title="判重与重新登记">
            判重只使用 <code>hostname</code>，MAC 不作为身份依据（虚拟网卡/克隆镜像可能复用）。
            已审批主机重复注册返回 409；管理员「重置令牌」后主机变为 pending，此时允许同一 hostname 重新登记并覆盖令牌，审批前数据不入库。
          </Callout>
        </Endpoint>
      </DocSection>

      <DocSection
        id="agent-report"
        title="被控端 · 上报"
        lead="每 5 秒一次完整快照。服务端用令牌识别主机，更新 last_seen、最新快照与进程快照，并按采样间隔落库。"
      >
        <Endpoint
          method="POST"
          path="/api/agent/report"
          auth="X-Agent-Token"
          summary="上报 CPU、GPU、内存、磁盘、网络、系统与进程快照。"
        >
          <div className="doc-h3">请求体</div>
          <FieldTable
            rows={[
              { name: "agent_id", type: "string", req: "必填", desc: "注册返回的主机 ID，必须与令牌匹配。" },
              { name: "agent_version", type: "string", req: "可选", desc: "Agent 版本号。" },
              { name: "timestamp", type: "integer", req: "可选", desc: "采集时间，epoch 秒。与服务端偏差超过 300 秒时以服务端时间为准。" },
              { name: "metrics", type: "object", req: "必填", desc: "指标对象，字段见下表。" },
              { name: "processes", type: "array<ProcessInfo>", req: "可选", desc: "Top 进程，最多 40 条，按 CPU 降序。" },
              { name: "gpu_processes", type: "array<GpuProcess>", req: "可选", desc: "占用 GPU 的进程列表。" }
            ]}
          />

          <div className="doc-h3">metrics.cpu</div>
          <FieldTable
            dense
            rows={[
              { name: "percent", type: "number", req: "必填", desc: "CPU 总占用，0–100。" },
              { name: "per_core", type: "array<number>", req: "可选", desc: "每个逻辑核心的占用，0–100，长度等于线程数。" },
              { name: "freq_mhz", type: "integer | null", req: "可选", desc: "当前频率，MHz。" },
              { name: "temp_c", type: "number | null", req: "可选", desc: "CPU 温度，℃；Windows 消费级平台通常为 null。" }
            ]}
          />

          <div className="doc-h3">metrics.memory</div>
          <FieldTable
            dense
            rows={[
              { name: "total", type: "integer", req: "必填", desc: "物理内存总量，字节。" },
              { name: "used", type: "integer", req: "必填", desc: "已用内存，字节。" },
              { name: "available", type: "integer", req: "可选", desc: "可用内存，字节。" },
              { name: "percent", type: "number", req: "必填", desc: "占用百分比，0–100。" },
              { name: "swap_total", type: "integer", req: "可选", desc: "交换区总量，字节。" },
              { name: "swap_used", type: "integer", req: "可选", desc: "交换区已用，字节。" }
            ]}
          />

          <div className="doc-h3">metrics.gpus[]</div>
          <FieldTable
            dense
            rows={[
              { name: "index", type: "integer", req: "必填", desc: "GPU 序号，从 0 开始。" },
              { name: "name", type: "string", req: "必填", desc: "显卡名称。" },
              { name: "vendor", type: "string", req: "可选", desc: "nvidia / amd / intel。" },
              { name: "util", type: "number | null", req: "可选", desc: "GPU 利用率，0–100；集显/未知驱动为 null。" },
              { name: "mem_used", type: "integer", req: "可选", desc: "已用显存，字节。" },
              { name: "mem_total", type: "integer", req: "可选", desc: "显存总量，字节。" },
              { name: "mem_percent", type: "number | null", req: "可选", desc: "显存占用百分比。" },
              { name: "temp", type: "number | null", req: "可选", desc: "GPU 温度，℃。" },
              { name: "power_w", type: "number | null", req: "可选", desc: "功耗，W。" },
              { name: "fan_percent", type: "number | null", req: "可选", desc: "风扇转速百分比。" },
              { name: "encoder", type: "number | null", req: "可选", desc: "编码器利用率，%。" },
              { name: "decoder", type: "number | null", req: "可选", desc: "解码器利用率，%。" }
            ]}
          />

          <div className="doc-h3">metrics.disks[]</div>
          <FieldTable
            dense
            rows={[
              { name: "device", type: "string", req: "必填", desc: "盘符或设备名。" },
              { name: "mountpoint", type: "string", req: "可选", desc: "挂载点。" },
              { name: "total", type: "integer", req: "可选", desc: "分区容量，字节。" },
              { name: "used", type: "integer", req: "可选", desc: "已用容量，字节。" },
              { name: "percent", type: "number | null", req: "可选", desc: "占用百分比。" },
              { name: "read_bps", type: "number | null", req: "可选", desc: "读取速率，B/s。" },
              { name: "write_bps", type: "number | null", req: "可选", desc: "写入速率，B/s。" },
              { name: "fstype", type: "string", req: "可选", desc: "文件系统。" }
            ]}
          />

          <div className="doc-h3">metrics 其余字段</div>
          <FieldTable
            dense
            rows={[
              { name: "disk_io.read_bps", type: "number", req: "可选", desc: "全系统磁盘读取速率，B/s；缺省时服务端回退为各分区之和。" },
              { name: "disk_io.write_bps", type: "number", req: "可选", desc: "全系统磁盘写入速率，B/s。" },
              { name: "network.rx_bps", type: "number", req: "可选", desc: "入站速率，B/s。" },
              { name: "network.tx_bps", type: "number", req: "可选", desc: "出站速率，B/s。" },
              { name: "network.interfaces[]", type: "array<object>", req: "可选", desc: "每网卡 { name, rx_bps, tx_bps, ip }。" },
              { name: "system.uptime", type: "integer", req: "可选", desc: "系统运行时长，秒。" },
              { name: "system.process_count", type: "integer", req: "可选", desc: "进程总数。" },
              { name: "system.thread_count", type: "integer", req: "可选", desc: "线程总数。" },
              { name: "system.boot_time", type: "integer", req: "可选", desc: "开机时间，epoch 秒。" },
              { name: "system.top_cpu_process", type: "string", req: "可选", desc: "CPU 最高进程名。" },
              { name: "system.top_mem_process", type: "string", req: "可选", desc: "内存最高进程名。" }
            ]}
          />

          <div className="doc-h3">processes[]</div>
          <FieldTable
            dense
            rows={[
              { name: "pid", type: "integer", req: "必填", desc: "进程 ID。" },
              { name: "name", type: "string", req: "必填", desc: "进程名，例如 blender.exe。" },
              { name: "cpu", type: "number", req: "可选", desc: "进程 CPU 占用，可超过 100（多核累计）。" },
              { name: "mem", type: "integer", req: "可选", desc: "RSS 内存，字节。" },
              { name: "user", type: "string | null", req: "可选", desc: "运行用户；无权限时为 null。" },
              { name: "exe", type: "string | null", req: "可选", desc: "可执行文件路径；无权限时为 null。" }
            ]}
          />

          <div className="doc-h3">gpu_processes[]</div>
          <FieldTable
            dense
            rows={[
              { name: "pid", type: "integer", req: "必填", desc: "进程 ID。" },
              { name: "name", type: "string", req: "必填", desc: "进程名。" },
              { name: "gpu_index", type: "integer", req: "必填", desc: "GPU 序号。" },
              { name: "mem", type: "integer | null", req: "可选", desc: "该进程占用的显存，字节；WDDM 下可能为 null。" }
            ]}
          />

          <div className="doc-h3">响应 200</div>
          <FieldTable
            dense
            rows={[
              { name: "ok", type: "boolean", req: "—", desc: "恒为 true。" },
              { name: "status", type: "pending|approved", req: "—", desc: "主机当前审批状态。" },
              { name: "server_time", type: "integer", req: "—", desc: "服务端时间。" },
              { name: "report_interval", type: "integer", req: "—", desc: "服务端建议的上报间隔，秒。" },
              { name: "message", type: "string", req: "—", desc: "待审批或禁用时的说明，正常为空字符串。" }
            ]}
          />

          <Callout tone="warn" title="待审批与禁用">
            pending 主机仍返回 200，但服务端只更新 last_seen，不入库样本；disabled 主机返回 403。
            服务端返回的 <code>report_interval</code> 会覆盖 Agent 本地配置，管理端修改后下一次心跳生效。
          </Callout>
        </Endpoint>
      </DocSection>

      <DocSection
        id="agent-autorun"
        title="被控端 · autorun 显存同步"
        lead="可选集成：autorun 启动器把本机运行中程序的显存占用同步给监控服务端，用于 GPU 资源板上的程序标签。"
      >
        <Endpoint
          method="POST"
          path="/api/agent/autorun"
          auth="X-Agent-Token"
          summary="上报运行中程序及其显存占用；不影响 Agent 常规上报。"
        >
          <div className="doc-h3">请求体</div>
          <FieldTable
            rows={[
              { name: "programs", type: "array<object>", req: "必填", desc: "运行中程序列表，最多 64 条。" },
              { name: "programs[].program_id", type: "string", req: "可选", desc: "autorun 程序 ID。" },
              { name: "programs[].name", type: "string", req: "必填", desc: "autorun 备注名；可带端口后缀，服务端展示时会去掉。" },
              { name: "programs[].pid", type: "integer | null", req: "可选", desc: "进程 PID。" },
              { name: "programs[].gpu_mem_mib", type: "integer", req: "必填", desc: "该程序占用的显存，MiB。" },
              { name: "programs[].status", type: "string", req: "可选", desc: "只接受 running；其他状态忽略。" }
            ]}
          />
          <div className="doc-h3">响应 200</div>
          <FieldTable
            dense
            rows={[
              { name: "ok", type: "boolean", req: "—", desc: "恒为 true。" },
              { name: "updated_at", type: "integer", req: "—", desc: "服务端接收时间。" },
              { name: "top", type: "object | null", req: "—", desc: "显存最高的程序；名称已去掉末尾端口，如「MSST API (7862)」→「MSST API」。" }
            ]}
          />
          <Callout tone="info" title="如何工作">
            autorun 读取本机 <code>%ProgramData%\HostMonitor\agent.json</code> 中的服务端地址与 Agent 令牌，
            每 10 秒推送一次。90 秒未更新则视为过期；GPU 资源板只在主机繁忙时显示程序标签，空闲主机不显示。未安装 Agent 时自动跳过。
          </Callout>
        </Endpoint>
      </DocSection>

      <DocSection
        id="agent-config"
        title="被控端 · 配置与注销"
        lead="用于获取服务端下发的采集参数，或在卸载/迁移前主动注销接入。"
      >
        <Endpoint method="GET" path="/api/agent/config" auth="X-Agent-Token" summary="获取上报间隔与主机状态。">
          <FieldTable
            dense
            rows={[
              { name: "report_interval", type: "integer", req: "—", desc: "上报间隔，秒。" },
              { name: "collect_processes", type: "boolean", req: "—", desc: "是否采集进程；当前恒为 true。" },
              { name: "status", type: "pending|approved|disabled", req: "—", desc: "主机审批状态。" },
              { name: "server_time", type: "integer", req: "—", desc: "服务端时间。" }
            ]}
          />
        </Endpoint>

        <Endpoint method="POST" path="/api/agent/unregister" auth="X-Agent-Token" summary="主动注销接入：清空令牌并将主机置为 disabled，历史数据保留。">
          <FieldTable
            dense
            rows={[{ name: "ok", type: "boolean", req: "—", desc: "恒为 true。" }]}
          />
        </Endpoint>
      </DocSection>
    </>
  );
}
