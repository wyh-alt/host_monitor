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
  const [idleGpuOnly, setIdleGpuOnly] = useState(false);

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
          return host.cpu.percent ?? -1;
        case "gpu":
          return host.gpu_util ?? -1;
        case "mem":
          return host.memory.percent ?? -1;
        case "state":
          return host.state === "offline" ? 3 : host.busy ? 0 : host.idle ? 2 : 1;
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
  }, [data, group, query, sortKey, sortAsc]);

  const gpuRows = useMemo(() => {
    if (!data) return [];
    return data.hosts
      .filter((host) => host.state === "online")
      .flatMap((host) =>
        host.gpus.filter((gpu) => gpu.util !== null).map((gpu) => ({ host, gpu }))
      )
      .filter((row) => (idleGpuOnly ? (row.gpu.util ?? 100) <= 10 : true))
      .sort((a, b) => (a.gpu.util ?? 101) - (b.gpu.util ?? 101))
      .slice(0, 14);
  }, [data, idleGpuOnly]);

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
          sub="CPU 或 GPU 高负载"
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
          label="空闲 GPU"
          value={
            <>
              {stats.gpu_idle}
              <span className="suffix"> / {stats.gpu_total}</span>
            </>
          }
          sub={`${(gpuIdleRatio * 100).toFixed(0)}% 的显卡可用于新任务`}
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
          subtitle={`闲置 ${stats.gpu_idle} 张`}
          actions={
            <button
              type="button"
              className={`btn btn--sm ${idleGpuOnly ? "btn--primary" : ""}`}
              onClick={() => setIdleGpuOnly((value) => !value)}
            >
              仅看空闲
            </button>
          }
          flush
        >
          <div className="gpu-board">
            {gpuRows.length === 0 ? (
              <EmptyState title="没有符合条件的 GPU" hint="关闭筛选或等待主机上报" />
            ) : (
              gpuRows.map(({ host, gpu }) => {
                const util = gpu.util;
                const tone = metricTone(util, 70, 90);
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
                        可用 {formatBytes(Math.max(0, gpu.mem_total - gpu.mem_used), 1)}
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
          subtitle={`${hosts.length} 台`}
          actions={
            <div className="row">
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
                    const cpuTone = metricTone(host.cpu.percent, 70, 88);
                    const gpuTone = metricTone(host.gpu_util, 70, 90);
                    const memTone = metricTone(host.memory.percent, 80, 92);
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
                            busy={host.busy}
                            idle={host.idle}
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
                              <span className="metric-value">{formatPercent(host.cpu.percent, 0)}</span>
                              <Sparkline values={host.spark.cpu} stroke="var(--c1)" />
                            </div>
                            <Meter value={clampPercent(host.cpu.percent)} tone={cpuTone} />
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
                                <span className="metric-value">{formatPercent(host.gpu_util, 0)}</span>
                                {host.gpus.filter((gpu) => gpu.util !== null).length > 1 && (
                                  <span className="dim mono" style={{ fontSize: 10 }}>
                                    ×{host.gpus.filter((gpu) => gpu.util !== null).length}
                                  </span>
                                )}
                                <Sparkline values={host.spark.gpu} stroke="var(--c2)" />
                              </div>
                              <Meter value={clampPercent(host.gpu_util)} tone={gpuTone} />
                            </div>
                          )}
                        </td>
                        <td>
                          <div className="metric-cell">
                            <div className="metric-line">
                              <span className="metric-value">{formatPercent(host.memory.percent, 0)}</span>
                              <span className="dim mono" style={{ fontSize: 10, marginLeft: "auto" }}>
                                {formatBytes(host.memory.used, 0)}
                              </span>
                            </div>
                            <Meter value={clampPercent(host.memory.percent)} tone={memTone} />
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
