import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  CircuitBoard,
  Cpu,
  Gauge,
  HardDrive,
  MemoryStick,
  Network,
  RefreshCw,
  Search,
  Server,
  Thermometer,
  Activity
} from "lucide-react";
import { api } from "../../shared/api";
import type { MemoryBreakdown, SeriesResponse } from "../../shared/types";
import {
  clampPercent,
  formatBytes,
  formatDate,
  formatDateTime,
  formatDuration,
  formatPercent,
  formatRate,
  formatTemp,
  formatTime,
  metricTone,
  shortGpuName,
  timeAgo
} from "../../shared/format";
import { useNow, usePolling } from "../../shared/hooks";
import { EmptyState, Meter, Panel, Segmented, StateBadge, Tag } from "../../shared/components";
import { EChart } from "../../shared/EChart";
import {
  CHART_FONT,
  PALETTE,
  emptyOption,
  legendBase,
  lineSeries,
  niceCeil,
  percentAxis,
  rateAxis,
  timeAxis,
  timeTooltipFormatter,
  tooltipBase
} from "../../shared/chartTheme";

type RangeKey = "1h" | "6h" | "24h" | "7d";

const RANGE_OPTIONS: { value: RangeKey; label: string }[] = [
  { value: "1h", label: "1 小时" },
  { value: "6h", label: "6 小时" },
  { value: "24h", label: "24 小时" },
  { value: "7d", label: "7 天" }
];

function Radial({
  value,
  tone,
  caption
}: {
  value: number | null;
  tone: "" | "warn" | "crit";
  caption?: string;
}) {
  const percent = clampPercent(value);
  const radius = 50;
  const circumference = 2 * Math.PI * radius;
  const color = tone === "crit" ? "var(--crit)" : tone === "warn" ? "var(--warn)" : "var(--accent)";
  return (
    <div className="radial" style={{ width: 112, height: 112 }}>
      <svg width={112} height={112} viewBox="0 0 112 112">
        <circle cx="56" cy="56" r={radius} fill="none" stroke="#e9eef5" strokeWidth="4" />
        <circle
          cx="56"
          cy="56"
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth="4"
          strokeDasharray={`${(circumference * percent) / 100} ${circumference}`}
        />
      </svg>
      <div className="radial__center">
        <span className="radial__value" style={{ color: value === null ? "var(--text-dim)" : undefined }}>
          {value === null ? "—" : Math.round(value)}
        </span>
        <span className="radial__unit">{caption ?? "%"}</span>
      </div>
    </div>
  );
}

function seriesOption(points: SeriesResponse["points"] | undefined, kind: "compute" | "gpu" | "net" | "disk", range: string) {
  if (!points || points.length === 0) return emptyOption("该时间范围暂无样本");
  const base = {
    animationDuration: 240,
    textStyle: { fontFamily: CHART_FONT },
    grid: { left: 44, right: 14, top: 12, bottom: 38 },
    tooltip: tooltipBase()
  };
  if (kind === "compute") {
    return {
      ...base,
      tooltip: { ...base.tooltip, formatter: timeTooltipFormatter("%") },
      legend: legendBase(2),
      xAxis: timeAxis(range),
      yAxis: percentAxis(),
      series: [
        lineSeries("CPU", points.map((p) => [p.ts * 1000, p.cpu]), PALETTE[0]),
        lineSeries("内存", points.map((p) => [p.ts * 1000, p.mem]), PALETTE[1])
      ]
    };
  }
  if (kind === "gpu") {
    return {
      ...base,
      tooltip: { ...base.tooltip, formatter: timeTooltipFormatter("%") },
      legend: legendBase(2),
      xAxis: timeAxis(range),
      yAxis: percentAxis(),
      series: [
        lineSeries("GPU 利用率", points.map((p) => [p.ts * 1000, p.gpu ?? 0]), PALETTE[2]),
        lineSeries("显存占用", points.map((p) => [p.ts * 1000, p.gpu_mem ?? 0]), PALETTE[3])
      ]
    };
  }
  if (kind === "net") {
    const maxRate = niceCeil(Math.max(1, ...points.map((p) => Math.max(p.net_rx, p.net_tx))));
    return {
      ...base,
      grid: { ...base.grid, left: 78 },
      tooltip: { ...base.tooltip, formatter: timeTooltipFormatter("rate") },
      legend: legendBase(2),
      xAxis: timeAxis(range),
      yAxis: rateAxis(maxRate),
      series: [
        lineSeries("入站", points.map((p) => [p.ts * 1000, p.net_rx]), PALETTE[0]),
        lineSeries("出站", points.map((p) => [p.ts * 1000, p.net_tx]), PALETTE[1])
      ]
    };
  }
  const maxDisk = niceCeil(Math.max(1, ...points.map((p) => Math.max(p.disk_read, p.disk_write))));
  return {
    ...base,
    grid: { ...base.grid, left: 78 },
    tooltip: { ...base.tooltip, formatter: timeTooltipFormatter("rate") },
    legend: legendBase(2),
    xAxis: timeAxis(range),
    yAxis: rateAxis(maxDisk),
    series: [
      lineSeries("读取", points.map((p) => [p.ts * 1000, p.disk_read]), PALETTE[2]),
      lineSeries("写入", points.map((p) => [p.ts * 1000, p.disk_write]), PALETTE[4])
    ]
  };
}

function Donut({
  breakdown,
  colors
}: {
  breakdown: MemoryBreakdown | null;
  colors: string[];
}) {
  const items = breakdown?.items?.filter((item) => item.mem > 0) ?? [];
  const total = breakdown?.total ?? 0;
  if (!breakdown || items.length === 0) {
    return <EmptyState title="暂无内存构成数据" hint="等待主机上报进程快照" />;
  }
  const colorOf = (index: number, name: string) =>
    name === "系统与缓存" ? "#cbd5e1" : colors[index % colors.length];
  const option = {
    animationDuration: 240,
    tooltip: {
      ...tooltipBase(),
      trigger: "item",
      formatter: (params: any) =>
        `<div class="ec-tip"><div class="ec-tip__time">${params.name}</div><div class="ec-tip__row"><i style="background:${params.color}"></i><span class="ec-tip__name">${formatBytes(params.value, 1)}</span><span class="ec-tip__value">${Number(params.percent).toFixed(1)}%</span></div></div>`
    },
    title: {
      text: formatBytes(total, 0),
      subtext: "物理内存",
      left: "35%",
      top: "41%",
      textAlign: "center" as const,
      textStyle: {
        color: "#101828",
        fontSize: 17,
        fontFamily: '"IBM Plex Mono", monospace',
        fontWeight: 400
      },
      subtextStyle: { color: "#8b97a9", fontSize: 10, fontFamily: CHART_FONT }
    },
    series: [
      {
        type: "pie" as const,
        radius: ["56%", "78%"],
        center: ["35%", "50%"],
        avoidLabelOverlap: true,
        itemStyle: { borderColor: "#ffffff", borderWidth: 2 },
        label: { show: false },
        emphasis: { scale: true, scaleSize: 3 },
        data: items.map((item, index) => ({
          name: item.name,
          value: item.mem,
          itemStyle: { color: colorOf(index, item.name) }
        }))
      }
    ]
  };
  return (
    <div className="donut-layout">
      <EChart option={option} height={236} />
      <div className="legend-list">
        {items.slice(0, 8).map((item, index) => (
          <div className="legend-row" key={item.name}>
            <i style={{ background: colorOf(index, item.name) }} />
            <span className="legend-row__name" title={item.name}>
              {item.name}
            </span>
            <span className="legend-row__value">{formatBytes(item.mem, 1)}</span>
            <span className="legend-row__pct">{item.percent.toFixed(0)}%</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function HostDetailPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const now = useNow();
  const [range, setRange] = useState<RangeKey>("1h");
  const [procSort, setProcSort] = useState<"cpu" | "mem">("cpu");
  const [procQuery, setProcQuery] = useState("");

  const detail = usePolling(() => api.host(id), 5000, [id]);
  const series = usePolling(() => api.series(id, range), 30000, [id, range]);
  const breakdown = usePolling(() => api.memoryBreakdown(id), 15000, [id]);

  const data = detail.data;
  const host = data?.host;
  const latest = data?.latest;

  const coreValues = latest?.cpu?.per_core ?? [];
  const maxGpuMem = host?.gpus.reduce((max, gpu) => Math.max(max, gpu.mem_percent ?? 0), 0) ?? 0;
  const diskMax = host?.disk_percent ?? 0;

  const processes = useMemo(() => {
    let list = data?.processes ?? [];
    const needle = procQuery.trim().toLowerCase();
    if (needle) {
      list = list.filter(
        (proc) => proc.name.toLowerCase().includes(needle) || String(proc.pid).includes(needle)
      );
    }
    return [...list]
      .sort((a, b) => (procSort === "cpu" ? b.cpu - a.cpu : b.mem - a.mem))
      .slice(0, 15);
  }, [data, procQuery, procSort]);

  const maxProcCpu = Math.max(1, ...processes.map((proc) => proc.cpu));
  const maxProcMem = Math.max(1, ...processes.map((proc) => proc.mem));

  if (detail.error && !data) {
    return (
      <>
        <div className="page-head">
          <div>
            <Link className="back-link" to="/">
              <ArrowLeft size={13} strokeWidth={1.8} />
              返回总览
            </Link>
            <h1 className="page-head__title">主机详情</h1>
          </div>
        </div>
        <Panel title="无法加载主机">
          <div className="banner banner--crit">{detail.error}</div>
          <div style={{ marginTop: 12 }}>
            <button className="btn" onClick={() => detail.refresh()}>
              重试
            </button>
          </div>
        </Panel>
      </>
    );
  }

  if (!data || !host) {
    return (
      <div className="loading-screen">
        <div className="loading-bar" />
        <span>正在读取主机信息…</span>
      </div>
    );
  }

  const gpuProcesses = data.gpu_processes ?? [];
  const cpuTemp = latest?.cpu?.temp_c ?? host.cpu.temp;
  const gpuTemp = host.gpus.reduce<number | null>(
    (max, gpu) => (gpu.temp === null ? max : Math.max(max ?? 0, gpu.temp)),
    null
  );

  return (
    <>
      <Link className="back-link" to="/">
        <ArrowLeft size={13} strokeWidth={1.8} />
        返回总览
      </Link>

      <div className="host-header">
        <div>
          <div className="host-header__title">
            <h1>{host.display_name}</h1>
            <StateBadge state={host.state} status={host.status} busy={host.busy} idle={host.idle} />
            {host.group && <Tag tone="group">{host.group}</Tag>}
            {host.owner && <Tag>{host.owner}</Tag>}
          </div>
          <div className="host-header__meta">
            <span>
              <Server size={12} strokeWidth={1.7} />
              {host.hostname}
            </span>
            <span>{host.os || "未知系统"}</span>
            <span className="mono">{host.ip || "—"}</span>
            <span>
              <Activity size={12} strokeWidth={1.7} />
              运行 {formatDuration(host.uptime)}
            </span>
            <span>
              <Thermometer size={12} strokeWidth={1.7} />
              CPU {formatTemp(cpuTemp)} · GPU {formatTemp(gpuTemp)}
            </span>
            <span className="dim">最近上报 {timeAgo(host.last_seen, now)}</span>
            <span className="dim">Agent {host.agent_version || "—"}</span>
          </div>
        </div>
        <div className="host-header__actions">
          <button
            className="btn"
            onClick={() => {
              detail.refresh();
              series.refresh();
              breakdown.refresh();
            }}
          >
            <RefreshCw size={13} strokeWidth={1.7} />
            刷新
          </button>
          <button className="btn" onClick={() => navigate("/")}>
            总览
          </button>
        </div>
      </div>

      <div className="gauge-grid">
        <Panel className="gauge-panel" bodyClassName="gauge-panel__body-wrap">
          <div className="gauge-panel__head">
            <span>CPU 使用率</span>
            <Cpu size={13} strokeWidth={1.7} />
          </div>
          <div className="gauge-panel__body">
            <Radial value={host.cpu.percent} tone={metricTone(host.cpu.percent, 70, 88)} />
            <div className="gauge-panel__sub">
              <span>
                <b>{formatPercent(host.cpu.percent, 1)}</b> 当前占用
              </span>
              <span>
                {host.cpu.cores} 核 / {host.cpu.threads} 线程
              </span>
              <span>主频 {latest?.cpu?.freq_mhz ? `${latest.cpu.freq_mhz} MHz` : "—"}</span>
              <span>温度 {formatTemp(cpuTemp)}</span>
            </div>
          </div>
          {coreValues.length > 0 && (
            <div className="core-strip" title="各逻辑核心负载">
              {coreValues.map((value, index) => (
                <span
                  key={index}
                  className={`core-bar ${metricTone(value, 70, 90) ? `core-bar--${metricTone(value, 70, 90)}` : ""}`}
                  title={`核心 ${index + 1}：${formatPercent(value, 0)}`}
                >
                  <i style={{ height: `${clampPercent(value)}%` }} />
                </span>
              ))}
            </div>
          )}
        </Panel>

        <Panel className="gauge-panel">
          <div className="gauge-panel__head">
            <span>内存占用</span>
            <MemoryStick size={13} strokeWidth={1.7} />
          </div>
          <div className="gauge-panel__body">
            <Radial value={host.memory.percent} tone={metricTone(host.memory.percent, 80, 92)} />
            <div className="gauge-panel__sub">
              <span>
                <b>{formatBytes(host.memory.used, 1)}</b> 已用
              </span>
              <span>共 {formatBytes(host.memory.total, 1)}</span>
              <span>
                交换 {formatBytes(latest?.memory?.swap_used ?? 0, 1)} /{" "}
                {formatBytes(latest?.memory?.swap_total ?? 0, 1)}
              </span>
              <span>进程 {host.process_count || "—"} 个</span>
            </div>
          </div>
        </Panel>

        <Panel className="gauge-panel">
          <div className="gauge-panel__head">
            <span>GPU 使用率</span>
            <CircuitBoard size={13} strokeWidth={1.7} />
          </div>
          <div className="gauge-panel__body">
            <Radial value={host.gpu_util} tone={metricTone(host.gpu_util, 70, 90)} caption="%" />
            <div className="gauge-panel__sub">
              {host.gpus.length === 0 ? (
                <span>无独立显卡</span>
              ) : (
                <>
                  <span>
                    <b>{formatPercent(host.gpu_util, 0)}</b> 最高占用
                  </span>
                  <span>{host.gpus.length} 张显卡</span>
                  <span>显存峰值 {formatPercent(maxGpuMem, 0)}</span>
                  <span>温度 {formatTemp(gpuTemp)}</span>
                </>
              )}
            </div>
          </div>
        </Panel>

        <Panel className="gauge-panel">
          <div className="gauge-panel__head">
            <span>磁盘占用</span>
            <HardDrive size={13} strokeWidth={1.7} />
          </div>
          <div className="gauge-panel__body">
            <Radial value={diskMax} tone={metricTone(diskMax, 85, 93)} />
            <div className="gauge-panel__sub">
              <span>
                <b>{formatPercent(diskMax, 1)}</b> 最高分区
              </span>
              {host.disks.slice(0, 2).map((disk) => (
                <span key={disk.device}>
                  {disk.device} {formatBytes(disk.used, 0)} / {formatBytes(disk.total, 0)}
                </span>
              ))}
              <span>运行 {formatDuration(host.uptime)}</span>
            </div>
          </div>
        </Panel>
      </div>

      <div className="section-row">
        <div className="section-row__title">
          <Gauge size={14} strokeWidth={1.7} />
          历史趋势
          <span className="dim" style={{ fontWeight: 400, fontSize: 11 }}>
            每 {series.data?.step ?? 15} 秒一个采样点
          </span>
        </div>
        <Segmented value={range} options={RANGE_OPTIONS} onChange={setRange} />
      </div>

      <div className="detail-grid">
        <Panel
          title="CPU 与内存"
          icon={<Cpu size={14} strokeWidth={1.7} />}
          actions={<span className="dim mono" style={{ fontSize: 11 }}>{series.data?.points.length ?? 0} 点</span>}
        >
          <EChart option={seriesOption(series.data?.points, "compute", range)} height={244} />
        </Panel>
        <Panel title="GPU 利用率与显存" icon={<CircuitBoard size={14} strokeWidth={1.7} />}>
          {host.gpus.length === 0 ? (
            <EmptyState title="该主机没有独立显卡" hint="集成显卡不提供利用率采集" />
          ) : (
            <EChart option={seriesOption(series.data?.points, "gpu", range)} height={244} />
          )}
        </Panel>
        <Panel title="网络吞吐" icon={<Network size={14} strokeWidth={1.7} />}>
          <EChart option={seriesOption(series.data?.points, "net", range)} height={220} />
        </Panel>
        <Panel title="磁盘吞吐" icon={<HardDrive size={14} strokeWidth={1.7} />}>
          <EChart option={seriesOption(series.data?.points, "disk", range)} height={220} />
        </Panel>
      </div>

      <div className="detail-bottom">
        <Panel
          title="进程列表"
          icon={<Activity size={14} strokeWidth={1.7} />}
          subtitle={`${data.processes.length} 个进程`}
          actions={
            <div className="proc-toolbar">
              <div className="row" style={{ position: "relative" }}>
                <Search
                  size={13}
                  strokeWidth={1.7}
                  style={{ position: "absolute", left: 9, color: "var(--text-dim)", pointerEvents: "none" }}
                />
                <input
                  className="input"
                  style={{ width: 150, height: 26, paddingLeft: 26, fontSize: 12 }}
                  placeholder="筛选进程"
                  value={procQuery}
                  onChange={(event) => setProcQuery(event.target.value)}
                />
              </div>
              <Segmented
                value={procSort}
                options={[
                  { value: "cpu", label: "按 CPU" },
                  { value: "mem", label: "按内存" }
                ]}
                onChange={setProcSort}
              />
            </div>
          }
          flush
        >
          <div className="table-scroll">
            <table className="table proc-table">
              <thead>
                <tr>
                  <th>进程</th>
                  <th style={{ width: 72 }}>PID</th>
                  <th style={{ width: 100 }}>用户</th>
                  <th style={{ width: 150 }}>CPU</th>
                  <th style={{ width: 170 }}>内存</th>
                </tr>
              </thead>
              <tbody>
                {processes.length === 0 ? (
                  <tr>
                    <td colSpan={5}>
                      <EmptyState title="没有匹配的进程" hint="尝试更换筛选条件" />
                    </td>
                  </tr>
                ) : (
                  processes.map((proc) => (
                    <tr key={`${proc.pid}-${proc.name}`}>
                      <td>
                        <div className="proc-name">
                          <b title={proc.exe || proc.name}>{proc.name}</b>
                        </div>
                      </td>
                      <td className="mono dim" style={{ fontSize: 10.5 }}>
                        {proc.pid}
                      </td>
                      <td className="dim" style={{ fontSize: 11.5 }}>
                        {proc.user || "—"}
                      </td>
                      <td>
                        <div className="proc-metric">
                          <span className="mono">{proc.cpu.toFixed(1)}%</span>
                          <Meter value={(proc.cpu / maxProcCpu) * 100} tone={metricTone(proc.cpu, 100, 200)} />
                        </div>
                      </td>
                      <td>
                        <div className="proc-metric">
                          <span className="mono">{formatBytes(proc.mem, 0)}</span>
                          <Meter value={(proc.mem / maxProcMem) * 100} />
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </Panel>

        <Panel title="内存占用构成" icon={<MemoryStick size={14} strokeWidth={1.7} />} subtitle="按应用聚合">
          <Donut breakdown={breakdown.data} colors={PALETTE} />
        </Panel>
      </div>

      <div className="detail-grid" style={{ gridTemplateColumns: host.gpus.length ? "1.35fr 1fr" : "1fr" }}>
        {host.gpus.length > 0 && (
          <Panel
            title="显卡明细"
            icon={<CircuitBoard size={14} strokeWidth={1.7} />}
            subtitle={`${host.gpus.length} 张`}
          >
            <div className="gpu-card-grid">
              {host.gpus.map((gpu) => {
                const procs = gpuProcesses.filter((proc) => proc.gpu_index === gpu.index);
                return (
                  <div className="gpu-card" key={gpu.index}>
                    <div className="gpu-card__head">
                      <div className="gpu-card__name">
                        <span className="gpu-card__index">GPU{gpu.index}</span>
                        {gpu.name}
                      </div>
                      <span
                        className="gpu-card__util"
                        style={{
                          color:
                            metricTone(gpu.util, 70, 90) === "crit"
                              ? "var(--crit)"
                              : metricTone(gpu.util, 70, 90) === "warn"
                                ? "var(--warn)"
                                : undefined
                        }}
                      >
                        {formatPercent(gpu.util, 0)}
                      </span>
                    </div>
                    <div style={{ marginTop: 8 }}>
                      <Meter value={clampPercent(gpu.util)} tone={metricTone(gpu.util, 70, 90)} height={5} />
                    </div>
                    <div className="gpu-card__rows">
                      <div className="gpu-card__row">
                        <span>显存</span>
                        <b>
                          {formatBytes(gpu.mem_used, 1)} / {formatBytes(gpu.mem_total, 1)}
                        </b>
                      </div>
                      <div className="gpu-card__row">
                        <span>温度</span>
                        <b>{formatTemp(gpu.temp)}</b>
                      </div>
                      <div className="gpu-card__row">
                        <span>功耗</span>
                        <b>{gpu.power_w !== null && gpu.power_w !== undefined ? `${gpu.power_w.toFixed(0)} W` : "—"}</b>
                      </div>
                      <div className="gpu-card__row">
                        <span>风扇</span>
                        <b>{gpu.fan_percent !== null && gpu.fan_percent !== undefined ? `${gpu.fan_percent.toFixed(0)}%` : "—"}</b>
                      </div>
                    </div>
                    <div className="gpu-card__procs">
                      {procs.length === 0
                        ? "当前无进程占用该显卡"
                        : procs.map((proc) => `${proc.name}（${formatBytes(proc.mem, 0)}）`).join(" · ")}
                    </div>
                  </div>
                );
              })}
            </div>
          </Panel>
        )}

        <Panel
          className={host.gpus.length ? "" : "span-2"}
          title="硬件配置"
          icon={<Server size={14} strokeWidth={1.7} />}
        >
          <div className="kv-list kv-list--grid">
            <div className="kv">
              <span>处理器</span>
              <b title={host.cpu.model}>{host.cpu.model || "—"}</b>
            </div>
            <div className="kv">
              <span>核心 / 线程</span>
              <b>
                {host.cpu.cores} / {host.cpu.threads}
              </b>
            </div>
            <div className="kv">
              <span>物理内存</span>
              <b>{formatBytes(host.memory.total, 1)}</b>
            </div>
            <div className="kv">
              <span>显卡</span>
              <b title={host.gpus.map((gpu) => gpu.name).join(" / ")}>
                {host.gpus.length ? host.gpus.map((gpu) => shortGpuName(gpu.name)).join(" / ") : "无"}
              </b>
            </div>
            <div className="kv">
              <span>磁盘</span>
              <b>{host.disks.map((disk) => `${disk.device} ${formatBytes(disk.total, 0)}`).join(" / ") || "—"}</b>
            </div>
            <div className="kv">
              <span>操作系统</span>
              <b>{host.os || "—"}</b>
            </div>
            <div className="kv">
              <span>主机名</span>
              <b>{host.hostname}</b>
            </div>
            <div className="kv">
              <span>IP 地址</span>
              <b>{host.ip || "—"}</b>
            </div>
            <div className="kv">
              <span>MAC</span>
              <b>{host.macs?.join(", ") || "—"}</b>
            </div>
            <div className="kv">
              <span>登记时间</span>
              <b>{formatDate(host.created_at)}</b>
            </div>
            <div className="kv">
              <span>主机 ID</span>
              <b className="mono" title={host.id} style={{ fontSize: 10.5 }}>
                {host.id}
              </b>
            </div>
            <div className="kv">
              <span>最近上报</span>
              <b>{formatDateTime(host.last_seen)}</b>
            </div>
          </div>
        </Panel>
      </div>

      <div className="page-foot">
        <span>
          主机编号 <span className="mono">{host.id.slice(0, 12)}</span>
        </span>
        <span>采样 {formatTime(series.data?.points[series.data.points.length - 1]?.ts)} · 刷新 5 秒</span>
        <span>Host Monitor 1.0</span>
      </div>
    </>
  );
}
