import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  ArrowDown,
  ArrowUp,
  CircuitBoard,
  Cpu,
  Flame,
  Gauge,
  Layers,
  MemoryStick,
  Search,
  Server,
  SlidersHorizontal
} from "lucide-react";
import type { FleetSeries, HostSummary, Overview } from "../../shared/types";
import { api } from "../../shared/api";
import {
  clampPercent,
  formatBytes,
  formatDuration,
  formatPercent,
  formatRate,
  formatTemp,
  formatTime,
  metricTone,
  shortGpuName,
  timeAgo
} from "../../shared/format";
import { useNow } from "../../shared/hooks";
import { EmptyState, Meter, Panel, Segmented, Sparkline, StateBadge, Tag } from "../../shared/components";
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
import type { LiveOverview } from "../../shared/hooks";

const METRIC_OPTIONS = [
  { value: "cpu", label: "CPU" },
  { value: "gpu", label: "GPU" },
  { value: "mem", label: "内存" },
  { value: "net", label: "网络" }
] as const;

const RANGE_OPTIONS = [
  { value: "1h", label: "1 小时" },
  { value: "6h", label: "6 小时" },
  { value: "24h", label: "24 小时" }
] as const;

type SortKey = "state" | "name" | "cpu" | "gpu" | "mem";
type OccupancyMode = "peak" | "instant";

const OCCUPANCY_OPTIONS = [
  { value: "peak", label: "窗口峰值" },
  { value: "instant", label: "全局瞬时" }
] as const;

function useOccupancyMode(storageKey: string): [OccupancyMode, (mode: OccupancyMode) => void] {
  const [mode, setMode] = useState<OccupancyMode>(() => {
    try {
      const saved = window.localStorage.getItem(storageKey);
      if (saved === "instant" || saved === "live") return "instant";
      if (saved === "peak" || saved === "avg") return "peak";
      return "peak";
    } catch {
      return "peak";
    }
  });
  useEffect(() => {
    try {
      window.localStorage.setItem(storageKey, mode);
    } catch {
      /* 隐私模式下忽略 */
    }
  }, [mode, storageKey]);
  return [mode, setMode];
}

function Kpi({
  icon,
  label,
  value,
  suffix,
  sub,
  tone
}: {
  icon: ReactNode;
  label: string;
  value: ReactNode;
  suffix?: string;
  sub?: string;
  tone?: "ok" | "warn" | "crit";
}) {
  return (
    <div className="kpi">
      <div className="kpi__top">
        <span className="kpi__label">{label}</span>
        <span className={`kpi__icon ${tone ? `kpi__icon--${tone}` : ""}`}>{icon}</span>
      </div>
      <div className="kpi__value">
        {value}
        {suffix && <span className="suffix">{suffix}</span>}
      </div>
      {sub && <div className={`kpi__sub ${tone ? `kpi__sub--${tone}` : ""}`}>{sub}</div>}
    </div>
  );
}

export function OverviewPage({ live }: { live: LiveOverview }) {
  const { data } = live;
  const navigate = useNavigate();
  const now = useNow();
  const [metric, setMetric] = useState<"cpu" | "gpu" | "mem" | "net">("cpu");
  const [range, setRange] = useState<"1h" | "6h" | "24h">("1h");
  const [fleet, setFleet] = useState<FleetSeries | null>(null);
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState("all");
  const [sortKey, setSortKey] = useState<SortKey>("state");
  const [sortAsc, setSortAsc] = useState(true);
  const [gpuMode, setGpuMode] = useOccupancyMode("hwm.overview.gpuMode");
  const [hostMode, setHostMode] = useOccupancyMode("hwm.overview.hostMode");

  useEffect(() => {
    let alive = true;
    const load = () => {
      api
        .fleetSeries(range, metric)
        .then((next) => {
          if (alive) setFleet(next);
        })
        .catch(() => undefined);
    };
    load();
    const timer = window.setInterval(load, 30000);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [range, metric]);

  const groups = useMemo(() => {
    const set = new Set<string>();
    data?.hosts.forEach((host) => host.group && set.add(host.group));
    return Array.from(set).sort();
  }, [data]);

  const hosts = useMemo(() => {
    let list = data?.hosts ?? [];
    if (group !== "all") list = list.filter((host) => host.group === group);
    const needle = query.trim().toLowerCase();
    if (needle) {
      list = list.filter((host) =>
        [host.display_name, host.hostname, host.group, host.owner, host.ip, ...host.tags]
          .join(" ")
          .toLowerCase()
          .includes(needle)
      );
    }
    const value = (host: HostSummary) => {
      switch (sortKey) {
        case "cpu":
          return (hostMode === "peak" ? host.peak_cpu ?? host.cpu.percent : host.cpu.percent) ?? -1;
        case "gpu":
          return (hostMode === "peak" ? host.peak_gpu ?? host.gpu_util : host.gpu_util) ?? -1;
        case "mem":
          return (hostMode === "peak" ? host.peak_mem ?? host.memory.percent : host.memory.percent) ?? -1;
        case "state": {
          if (host.state === "offline") return 3;
          const cpu = hostMode === "peak" ? host.peak_cpu ?? host.cpu.percent : host.cpu.percent;
          const gpu = hostMode === "peak" ? host.peak_gpu ?? host.gpu_util : host.gpu_util;
          const mem = hostMode === "peak" ? host.peak_mem ?? host.memory.percent : host.memory.percent;
          const busy = host.state === "online" && (
            hostMode === "peak" && host.peak_busy !== undefined
              ? host.peak_busy
              : (cpu ?? 0) >= (data?.settings?.cpu_busy_threshold ?? 70)
                || (gpu ?? 0) >= (data?.settings?.gpu_busy_threshold ?? 60)
                || (mem ?? 0) >= (data?.settings?.mem_busy_threshold ?? 85)
          );
          const idle = !busy && (cpu ?? 0) <= 25 && (gpu === null || gpu <= 10) && (mem ?? 0) <= 70;
          return busy ? 0 : idle ? 2 : 1;
        }
        default:
          return host.display_name.toLowerCase();
      }
    };
    return [...list].sort((a, b) => {
      const left = value(a);
      const right = value(b);
      if (typeof left === "string" || typeof right === "string") {
        return String(left).localeCompare(String(right)) * (sortAsc ? 1 : -1);
      }
      return (Number(left) - Number(right)) * (sortAsc ? 1 : -1);
    });
  }, [data, group, query, sortKey, sortAsc, hostMode]);

  const gpuView = useMemo(() => {
    if (!data) return { rows: [], idle: 0 };
    const all = data.hosts
      .filter((host) => host.state === "online")
      .flatMap((host) =>
        host.gpus
          .filter((gpu) => gpu.util !== null)
          .map((gpu) => ({
            host,
            gpu,
            util: gpuMode === "peak" ? gpu.peak_util ?? gpu.util : gpu.util,
            memUsed: gpuMode === "peak" ? gpu.peak_mem_used ?? gpu.mem_used : gpu.mem_used
          }))
      );
    const isIdle = (row: (typeof all)[number]) =>
      gpuMode === "peak" ? row.gpu.idle === true : (row.gpu.util ?? 100) <= 10;
    const idle = all.filter(isIdle).length;
    const rows = all
      .sort((a, b) => (a.util ?? 101) - (b.util ?? 101))
      .slice(0, 14);
    return { rows, idle };
  }, [data, gpuMode]);

  const option = useMemo(() => {
    if (!fleet || fleet.series.length === 0) return emptyOption("暂无历史样本，等待主机上报");
    const isRate = metric === "net";
    const maxRate = isRate
      ? niceCeil(Math.max(1, ...fleet.series.flatMap((item) => item.points.map((point) => point[1]))))
      : 0;
    return {
      animationDuration: 260,
      color: PALETTE,
      textStyle: { fontFamily: CHART_FONT },
      grid: { left: isRate ? 62 : 46, right: 16, top: 14, bottom: 44 },
      tooltip: { ...tooltipBase(), formatter: timeTooltipFormatter(isRate ? "rate" : "%") },
      legend: legendBase(fleet.series.length),
      xAxis: timeAxis(range),
      yAxis: isRate ? rateAxis(maxRate) : percentAxis(100),
      series: fleet.series.map((item, index) =>
        lineSeries(
          item.name,
          item.points.map(([ts, value]) => [ts * 1000, value]),
          PALETTE[index % PALETTE.length],
          { width: 1.4 }
        )
      )
    };
  }, [fleet, metric, range]);

  if (!data) {
    return (
      <div className="loading-screen">
        <div className="loading-bar" />
        <span>{live.error ? `无法连接监控服务：${live.error}` : "正在连接监控服务…"}</span>
      </div>
    );
  }

  const stats = data.stats;
  const latestReport = data.hosts.reduce((max, host) => Math.max(max, host.last_seen || 0), 0);
  const memPercent = stats.mem_total ? (stats.mem_used / stats.mem_total) * 100 : null;
  const gpuIdleRatio = stats.gpu_total ? stats.gpu_idle / stats.gpu_total : 0;
  const discreteGpus = data.hosts.flatMap((host) => host.gpus.filter((gpu) => gpu.util !== null));
  const vramUsed = discreteGpus.reduce((sum, gpu) => sum + gpu.mem_used, 0);
  const vramTotal = discreteGpus.reduce((sum, gpu) => sum + gpu.mem_total, 0);
  const vramPercent = vramTotal ? (vramUsed / vramTotal) * 100 : null;

  const toggleSort = (key: SortKey) => {
    if (key === sortKey) setSortAsc((value) => !value);
    else {
      setSortKey(key);
      setSortAsc(key !== "cpu" && key !== "gpu" && key !== "mem");
    }
  };

  const sortIcon = (key: SortKey) =>
    sortKey === key ? (
      sortAsc ? <ArrowUp size={11} strokeWidth={1.8} /> : <ArrowDown size={11} strokeWidth={1.8} />
    ) : null;

  return (
    <>
      <div className="page-head">
        <div>
          <div className="page-head__label">监控总览</div>
          <h1 className="page-head__title">{data.site_name}</h1>
        </div>
        <div className="page-head__meta">
          <span>
            共 {stats.total} 台主机 · 在线 {stats.online} 台
          </span>
          <span className="dim">·</span>
          <span>最新上报 {latestReport ? formatTime(latestReport) : "—"}</span>
        </div>
      </div>

      <div className="kpi-strip">
        <Kpi
          icon={<Server size={12} strokeWidth={1.7} />}
          label="在线主机"
          value={
            <>
              {stats.online}
              <span className="suffix"> / {stats.total}</span>
            </>
          }
          sub={`离线 ${stats.offline} · 待审批 ${stats.pending}`}
          tone={stats.offline > 0 ? "warn" : undefined}
        />
        <Kpi
          icon={<Flame size={12} strokeWidth={1.7} />}
          label="繁忙"
          value={stats.busy}
          sub="窗口内出现过高负载"
          tone={stats.busy > 0 ? "warn" : undefined}
        />
        <Kpi
          icon={<Gauge size={12} strokeWidth={1.7} />}
          label="空闲"
          value={stats.idle}
          sub={`连续 ${data.settings?.idle_window_min ?? 30} 分钟无高峰`}
          tone={stats.idle > 0 ? "ok" : undefined}
        />
        <Kpi
          icon={<Cpu size={12} strokeWidth={1.7} />}
          label="平均 CPU"
          value={formatPercent(stats.cpu_avg, 1)}
          sub={`${stats.online} 台在线主机均值`}
        />
        <Kpi
          icon={<CircuitBoard size={12} strokeWidth={1.7} />}
          label="平均 GPU"
          value={formatPercent(stats.gpu_avg, 1)}
          sub="全部 GPU 平均利用率"
        />
        <Kpi
          icon={<Activity size={12} strokeWidth={1.7} />}
          label="稳定空闲 GPU"
          value={
            <>
              {stats.gpu_idle}
              <span className="suffix"> / {stats.gpu_total}</span>
            </>
          }
          sub={`窗口内稳定 ${(gpuIdleRatio * 100).toFixed(0)}%`}
          tone={stats.gpu_idle > 0 ? "ok" : "warn"}
        />
        <Kpi
          icon={<Layers size={12} strokeWidth={1.7} />}
          label="显存占用"
          value={formatPercent(vramPercent, 0)}
          sub={`${formatBytes(vramUsed, 0)} / ${formatBytes(vramTotal, 0)}`}
          tone={vramPercent !== null && vramPercent > 88 ? "warn" : undefined}
        />
        <Kpi
          icon={<MemoryStick size={12} strokeWidth={1.7} />}
          label="内存占用"
          value={formatPercent(memPercent, 0)}
          sub={`${formatBytes(stats.mem_used, 0)} / ${formatBytes(stats.mem_total, 0)}`}
          tone={memPercent !== null && memPercent > 85 ? "warn" : undefined}
        />
      </div>

      <div className="overview-grid">
        <Panel
          title="整队负载趋势"
          icon={<Activity size={14} strokeWidth={1.7} />}
          subtitle={`${fleet?.series.length ?? 0} 台主机`}
          actions={
            <>
              <Segmented value={metric} options={[...METRIC_OPTIONS]} onChange={setMetric} />
              <Segmented value={range} options={[...RANGE_OPTIONS]} onChange={setRange} />
            </>
          }
          bodyClassName="panel__body"
        >
          <EChart option={option} height={296} />
        </Panel>

        <Panel
          title="GPU 资源板"
          icon={<CircuitBoard size={14} strokeWidth={1.7} />}
          subtitle={`闲置 ${gpuView.idle} 张`}
          actions={<Segmented value={gpuMode} options={[...OCCUPANCY_OPTIONS]} onChange={setGpuMode} />}
          flush
        >
          <div className="gpu-board">
            {gpuView.rows.length === 0 ? (
              <EmptyState title="暂无 GPU 数据" hint="等待主机上报" />
            ) : (
              gpuView.rows.map(({ host, gpu, util, memUsed }) => {
                const tone = metricTone(util, 70, 90);
                const busyForTag = gpuMode === "peak" ? host.peak_busy ?? host.busy : host.busy;
                const topProgram = busyForTag && !host.autorun?.stale ? host.autorun?.top ?? null : null;
                return (
                  <button
                    type="button"
                    className="gpu-item"
                    key={`${host.id}-${gpu.index}`}
                    onClick={() => navigate(`/host/${host.id}`)}
                  >
                    <div>
                      <div className="gpu-item__host">
                        <b>{host.display_name}</b>
                        {topProgram && (
                          <span
                            className="gpu-program-tag"
                            title={`${topProgram.name}${topProgram.pid ? ` · PID ${topProgram.pid}` : ""} · ${formatBytes(topProgram.gpu_mem_mib * 1024 * 1024, 1)} 显存`}
                          >
                            {topProgram.display_name}
                          </span>
                        )}
                        {host.group && <Tag tone="group">{host.group}</Tag>}
                      </div>
                      <div className="gpu-item__card">
                        GPU{gpu.index} · {shortGpuName(gpu.name)} · {formatBytes(gpu.mem_total, 0)}
                      </div>
                    </div>
                    <div className="gpu-item__stats">
                      <span className="gpu-item__util" style={{ color: util === null ? "var(--text-dim)" : undefined }}>
                        {formatPercent(util, 0)}
                      </span>
                      <span className="gpu-item__temp">{formatTemp(gpu.temp)}</span>
                    </div>
                    <div className="gpu-item__bar">
                      <Meter value={clampPercent(util)} tone={tone} />
                      <span className="gpu-item__free">
                        可用 {formatBytes(Math.max(0, gpu.mem_total - memUsed), 1)}
                      </span>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </Panel>
      </div>

      <div className="bottom-grid">
        <Panel
          title="主机清单"
          icon={<Server size={14} strokeWidth={1.7} />}
          subtitle={`${hosts.length} 台 · ${hostMode === "peak" ? "窗口峰值" : "全局瞬时"}`}
          actions={
            <div className="row">
              <Segmented value={hostMode} options={[...OCCUPANCY_OPTIONS]} onChange={setHostMode} />
              <div className="row" style={{ position: "relative" }}>
                <Search
                  size={13}
                  strokeWidth={1.7}
                  style={{ position: "absolute", left: 9, color: "var(--text-dim)", pointerEvents: "none" }}
                />
                <input
                  className="input"
                  style={{ width: 168, paddingLeft: 27 }}
                  placeholder="搜索主机 / 负责人"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                />
              </div>
              <select className="select" value={group} onChange={(event) => setGroup(event.target.value)}>
                <option value="all">全部分组</option>
                {groups.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </div>
          }
          flush
          bodyClassName=""
        >
          <div className="table-scroll">
            <table className="table host-table">
              <colgroup>
                <col style={{ width: 88 }} />
                <col style={{ width: 176 }} />
                <col style={{ width: 96 }} />
                <col style={{ width: 168 }} />
                <col style={{ width: 168 }} />
                <col style={{ width: 150 }} />
                <col style={{ width: 92 }} />
                <col style={{ width: 116 }} />
                <col style={{ width: 128 }} />
                <col style={{ width: 96 }} />
              </colgroup>
              <thead>
                <tr>
                  <th className="th-sort">
                    <button type="button" onClick={() => toggleSort("state")}>
                      状态 {sortIcon("state")}
                    </button>
                  </th>
                  <th className="th-sort">
                    <button type="button" onClick={() => toggleSort("name")}>
                      主机 {sortIcon("name")}
                    </button>
                  </th>
                  <th>分组</th>
                  <th className="th-sort">
                    <button type="button" onClick={() => toggleSort("cpu")}>
                      CPU {sortIcon("cpu")}
                    </button>
                  </th>
                  <th className="th-sort">
                    <button type="button" onClick={() => toggleSort("gpu")}>
                      GPU {sortIcon("gpu")}
                    </button>
                  </th>
                  <th className="th-sort">
                    <button type="button" onClick={() => toggleSort("mem")}>
                      内存 {sortIcon("mem")}
                    </button>
                  </th>
                  <th>温度</th>
                  <th>运行时长</th>
                  <th>地址</th>
                  <th>最近上报</th>
                </tr>
              </thead>
              <tbody>
                {hosts.length === 0 ? (
                  <tr>
                    <td colSpan={10}>
                      <EmptyState
                        icon={<SlidersHorizontal size={20} strokeWidth={1.5} />}
                        title="没有匹配的主机"
                        hint="调整搜索关键字或分组筛选"
                      />
                    </td>
                  </tr>
                ) : (
                  hosts.map((host) => {
                    const cpuValue = hostMode === "peak" ? host.peak_cpu ?? host.cpu.percent : host.cpu.percent;
                    const gpuValue = hostMode === "peak" ? host.peak_gpu ?? host.gpu_util : host.gpu_util;
                    const memValue = hostMode === "peak" ? host.peak_mem ?? host.memory.percent : host.memory.percent;
                    const memUsed = hostMode === "peak" ? host.peak_mem_used ?? host.memory.used : host.memory.used;
                    const busyFromValues = host.state === "online" && (
                      (cpuValue ?? 0) >= (data.settings?.cpu_busy_threshold ?? 70)
                      || (gpuValue ?? 0) >= (data.settings?.gpu_busy_threshold ?? 60)
                      || (memValue ?? 0) >= (data.settings?.mem_busy_threshold ?? 85)
                    );
                    const busyValue = host.state === "online" && (
                      hostMode === "peak" ? host.peak_busy ?? busyFromValues : busyFromValues
                    );
                    const idleValue = host.state === "online" && !busyValue
                      && (cpuValue ?? 0) <= 25
                      && (gpuValue === null || gpuValue <= 10)
                      && (memValue ?? 0) <= 70;
                    const cpuTone = metricTone(cpuValue, 70, 88);
                    const gpuTone = metricTone(gpuValue, 70, 90);
                    const memTone = metricTone(memValue, 80, 92);
                    const gpuTemp = host.gpus.reduce<number | null>(
                      (max, gpu) => (gpu.temp === null ? max : Math.max(max ?? 0, gpu.temp)),
                      null
                    );
                    return (
                      <tr
                        key={host.id}
                        className={`is-clickable ${host.state === "offline" ? "is-offline" : ""}`}
                        onClick={() => navigate(`/host/${host.id}`)}
                      >
                        <td>
                          <StateBadge
                            state={host.state}
                            status={host.status}
                            busy={busyValue}
                            idle={idleValue}
                          />
                        </td>
                        <td>
                          <div className="host-name">
                            <b>{host.display_name}</b>
                            <span>{host.hostname}</span>
                          </div>
                        </td>
                        <td>{host.group ? <Tag tone="group">{host.group}</Tag> : <span className="dim">—</span>}</td>
                        <td>
                          <div className="metric-cell">
                            <div className="metric-line">
                              <span className="metric-value">{formatPercent(cpuValue, 0)}</span>
                              <Sparkline values={host.spark.cpu} stroke="var(--c1)" />
                            </div>
                            <Meter value={clampPercent(cpuValue)} tone={cpuTone} />
                          </div>
                        </td>
                        <td>
                          {host.gpus.length === 0 ? (
                            <span className="dim mono" style={{ fontSize: 11 }}>无 GPU</span>
                          ) : host.gpus.every((gpu) => gpu.util === null) ? (
                            <span className="dim mono" style={{ fontSize: 11 }}>集显</span>
                          ) : (
                            <div className="metric-cell">
                              <div className="metric-line">
                                <span className="metric-value">{formatPercent(gpuValue, 0)}</span>
                                {host.gpus.filter((gpu) => gpu.util !== null).length > 1 && (
                                  <span className="dim mono" style={{ fontSize: 10 }}>
                                    ×{host.gpus.filter((gpu) => gpu.util !== null).length}
                                  </span>
                                )}
                                <Sparkline values={host.spark.gpu} stroke="var(--c2)" />
                              </div>
                              <Meter value={clampPercent(gpuValue)} tone={gpuTone} />
                            </div>
                          )}
                        </td>
                        <td>
                          <div className="metric-cell">
                            <div className="metric-line">
                              <span className="metric-value">{formatPercent(memValue, 0)}</span>
                              <span className="dim mono" style={{ fontSize: 10, marginLeft: "auto" }}>
                                {formatBytes(memUsed ?? 0, 0)}
                              </span>
                            </div>
                            <Meter value={clampPercent(memValue)} tone={memTone} />
                          </div>
                        </td>
                        <td>
                          <div className="temp-cell">
                            {formatTemp(host.cpu.temp)}
                            <span>GPU {formatTemp(gpuTemp)}</span>
                          </div>
                        </td>
                        <td className="uptime-cell">{formatDuration(host.uptime)}</td>
                        <td className="mono dim" style={{ fontSize: 11 }}>
                          {host.ip || "—"}
                        </td>
                        <td className={`lastseen ${host.state === "offline" ? "lastseen--stale" : ""}`}>
                          {host.state === "offline" ? timeAgo(host.last_seen, now) : "刚刚"}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </Panel>

        <Panel
          title="运行事件"
          icon={<Activity size={14} strokeWidth={1.7} />}
          subtitle="最近 12 条"
          flush
        >
          <div className="events">
            {data.events.length === 0 ? (
              <EmptyState title="暂无事件" hint="主机上线、离线与负载变化会记录在此" />
            ) : (
              data.events.map((event) => (
                <div className={`event event--${event.level}`} key={event.id}>
                  <span className="event__time">{formatTime(event.ts)}</span>
                  <i className="event__mark" />
                  <div className="event__text">
                    {event.message}
                    <span className="event__meta">
                      {event.host_name}
                      {event.host_id ? ` · ${event.host_id.slice(0, 8)}` : ""}
                    </span>
                  </div>
                </div>
              ))
            )}
          </div>
        </Panel>
      </div>

      <div className="page-foot">
        <span>上报间隔 {data.settings?.report_interval_sec ?? 5}s · 界面推送 {data.settings?.push_interval_sec ?? 3}s · 历史样本按管理端保留策略存储</span>
        <span className="mono">
          {formatRate(data.hosts.reduce((sum, host) => sum + host.net.rx_bps, 0))} 入站 ·{" "}
          {formatRate(data.hosts.reduce((sum, host) => sum + host.net.tx_bps, 0))} 出站
        </span>
        <span>Host Monitor 1.0</span>
      </div>
    </>
  );
}
