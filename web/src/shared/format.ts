import type { HostState, HostStatus } from "./types";

export const EMPTY = "—";

const pad = (value: number) => String(value).padStart(2, "0");

export function formatBytes(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return EMPTY;
  if (value < 1024) return `${Math.round(value)} B`;
  const units = ["KB", "MB", "GB", "TB", "PB"];
  let size = value / 1024;
  let index = 0;
  while (size >= 1024 && index < units.length - 1) {
    size /= 1024;
    index += 1;
  }
  return `${size.toFixed(size >= 100 ? 0 : digits)} ${units[index]}`;
}

export function formatRate(value: number | null | undefined): string {
  if (value === null || value === undefined) return EMPTY;
  if (value < 1000) return `${Math.round(value)} B/s`;
  const units = ["KB", "MB", "GB", "TB"];
  let size = value / 1000;
  let index = 0;
  while (size >= 1000 && index < units.length - 1) {
    size /= 1000;
    index += 1;
  }
  return `${size.toFixed(size >= 100 ? 0 : 1)} ${units[index]}/s`;
}

export function formatPercent(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return EMPTY;
  return `${value.toFixed(digits)}%`;
}

export function formatNumber(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined) return EMPTY;
  return value.toLocaleString("zh-CN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function formatTemp(value: number | null | undefined): string {
  if (value === null || value === undefined) return EMPTY;
  return `${Math.round(value)}°C`;
}

export function formatDuration(seconds: number | null | undefined): string {
  if (!seconds || seconds <= 0) return EMPTY;
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (days > 0) return `${days} 天 ${hours} 小时`;
  if (hours > 0) return `${hours} 小时 ${minutes} 分`;
  return `${minutes} 分`;
}

export function formatClock(ts: number | null | undefined): string {
  if (!ts) return EMPTY;
  const d = new Date(ts * 1000);
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

export function formatTime(ts: number | null | undefined): string {
  if (!ts) return EMPTY;
  const d = new Date(ts * 1000);
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function formatDateTime(ts: number | null | undefined): string {
  if (!ts) return EMPTY;
  const d = new Date(ts * 1000);
  return `${d.getMonth() + 1}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function formatDate(ts: number | null | undefined): string {
  if (!ts) return EMPTY;
  const d = new Date(ts * 1000);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function timeAgo(ts: number | null | undefined, now = Date.now() / 1000): string {
  if (!ts) return "从未";
  const diff = Math.max(0, now - ts);
  if (diff < 5) return "刚刚";
  if (diff < 60) return `${Math.floor(diff)} 秒前`;
  if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`;
  if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`;
  return `${Math.floor(diff / 86400)} 天前`;
}

export function clampPercent(value: number | null | undefined): number {
  if (value === null || value === undefined || Number.isNaN(value)) return 0;
  return Math.max(0, Math.min(100, value));
}

export function metricTone(value: number | null | undefined, warn = 70, crit = 88): "" | "warn" | "crit" {
  if (value === null || value === undefined) return "";
  if (value >= crit) return "crit";
  if (value >= warn) return "warn";
  return "";
}

export interface StateInfo {
  label: string;
  tone: "online" | "busy" | "idle" | "offline" | "pending" | "disabled";
}

export function hostStateInfo(host: {
  state: HostState;
  status: HostStatus;
  busy: boolean;
  idle: boolean;
}): StateInfo {
  if (host.status === "pending") return { label: "待审批", tone: "pending" };
  if (host.status === "disabled") return { label: "已禁用", tone: "disabled" };
  if (host.state === "offline") return { label: "离线", tone: "offline" };
  if (host.busy) return { label: "繁忙", tone: "busy" };
  if (host.idle) return { label: "空闲", tone: "idle" };
  return { label: "在线", tone: "online" };
}

export function shortGpuName(name: string | null | undefined): string {
  if (!name) return EMPTY;
  return name
    .replace(/NVIDIA\s+/i, "")
    .replace(/GeForce\s+/i, "")
    .replace(/Intel\(R\)\s+/i, "Intel ")
    .replace(/AMD\s+/i, "")
    .replace(/\(R\)/g, "")
    .replace(/\(TM\)/g, "")
    .trim();
}

export function rangeLabel(range: string): string {
  return { "1h": "1 小时", "6h": "6 小时", "24h": "24 小时", "7d": "7 天" }[range] ?? range;
}

export function seriesRangeToMs(range: string): number {
  return { "1h": 3600_000, "6h": 21_600_000, "24h": 86_400_000, "7d": 604_800_000 }[range] ?? 3_600_000;
}
