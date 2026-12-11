export type HostState = "online" | "offline";
export type HostStatus = "pending" | "approved" | "disabled";

export interface GpuMetric {
  index: number;
  name: string;
  vendor?: string | null;
  util: number | null;
  mem_used: number;
  mem_total: number;
  mem_percent: number | null;
  temp: number | null;
  power_w?: number | null;
  fan_percent?: number | null;
  encoder?: number | null;
  decoder?: number | null;
  idle?: boolean;
  last_active_at?: number | null;
  idle_for_sec?: number | null;
  peak_util?: number | null;
  peak_mem_used?: number | null;
  peak_mem_percent?: number | null;
  peak_temp?: number | null;
}

export interface DiskMetric {
  device: string;
  mountpoint?: string;
  total: number;
  used: number;
  percent: number | null;
  read_bps?: number | null;
  write_bps?: number | null;
  fstype?: string;
}

export interface CpuInfo {
  model: string;
  cores: number;
  threads: number;
  percent: number | null;
  temp: number | null;
  freq_mhz?: number | null;
}

export interface MemoryInfo {
  total: number;
  used: number;
  percent: number | null;
  swap_total?: number;
  swap_used?: number;
  available?: number;
}

export interface AutorunProgram {
  name: string;
  display_name: string;
  pid?: number | null;
  gpu_mem_mib: number;
}

export interface AutorunSnapshot {
  updated_at: number;
  stale: boolean;
  top: AutorunProgram | null;
  programs: AutorunProgram[];
}
export interface HostSummary {
  id: string;
  display_name: string;
  hostname: string;
  group: string;
  owner: string;
  tags: string[];
  status: HostStatus;
  state: HostState;
  busy: boolean;
  idle: boolean;
  last_busy_at: number | null;
  idle_for_sec: number | null;
  peak_cpu?: number | null;
  peak_gpu?: number | null;
  peak_mem?: number | null;
  peak_mem_used?: number | null;
  peak_window_min?: number;
  peak_busy?: boolean;
  autorun?: AutorunSnapshot;
  ip: string;
  os: string;
  agent_version: string;
  last_seen: number;
  uptime: number;
  cpu: CpuInfo;
  memory: MemoryInfo;
  gpus: GpuMetric[];
  gpu_util: number | null;
  gpu_mem_percent: number | null;
  gpu_free_mem: number;
  disks: DiskMetric[];
  disk_percent: number;
  net: { rx_bps: number; tx_bps: number };
  process_count: number;
  top_process: { name: string; cpu: number | null } | null;
  spark: { cpu: number[]; gpu: number[]; mem: number[] };
}

export interface FleetStats {
  total: number;
  online: number;
  busy: number;
  idle: number;
  offline: number;
  pending: number;
  gpu_total: number;
  gpu_idle: number;
  gpu_util_avg: number | null;
  cpu_avg: number | null;
  gpu_avg: number | null;
  mem_used: number;
  mem_total: number;
}

export interface EventItem {
  id: number;
  ts: number;
  host_id: string | null;
  host_name: string;
  level: "info" | "warn" | "crit";
  kind: string;
  message: string;
}

export interface Overview {
  generated_at: number;
  site_name: string;
  stats: FleetStats;
  hosts: HostSummary[];
  events: EventItem[];
  settings?: {
    report_interval_sec: number;
    push_interval_sec?: number;
    offline_after_sec: number;
    default_range: string;
    cpu_busy_threshold: number;
    gpu_busy_threshold: number;
    mem_busy_threshold: number;
    idle_window_min: number;
  };
}

export interface SeriesPoint {
  ts: number;
  cpu: number;
  mem: number;
  gpu: number | null;
  gpu_mem: number | null;
  net_rx: number;
  net_tx: number;
  disk_read: number;
  disk_write: number;
  temp: number | null;
  gpu_temp: number | null;
  mem_used: number;
  mem_total: number;
}

export interface SeriesResponse {
  host_id: string;
  range: string;
  step: number;
  points: SeriesPoint[];
}

export interface FleetSeries {
  range: string;
  step: number;
  metric: string;
  series: { host_id: string; name: string; points: [number, number][] }[];
}

export interface ProcessItem {
  pid: number;
  name: string;
  cpu: number;
  mem: number;
  user?: string;
  exe?: string;
}

export interface GpuProcess {
  pid: number;
  name: string;
  gpu_index: number;
  mem: number;
}

export interface LatestMetrics {
  ts?: number;
  cpu?: {
    percent: number | null;
    per_core: number[];
    freq_mhz: number | null;
    temp_c: number | null;
  };
  memory?: {
    total: number;
    used: number;
    available: number;
    percent: number | null;
    swap_total: number;
    swap_used: number;
  };
  gpus?: GpuMetric[];
  disks?: DiskMetric[];
  disk_io?: { read_bps: number; write_bps: number };
  network?: {
    rx_bps: number;
    tx_bps: number;
    interfaces: { name: string; rx_bps: number; tx_bps: number; ip: string }[];
  };
  system?: {
    uptime: number;
    process_count: number;
    thread_count: number;
    boot_time: number;
  };
}

export interface HostDetail {
  host: HostSummary & {
    address: string;
    note: string;
    arch: string;
    boot_time: number;
    macs: string[];
    created_at: number;
    summary?: HostSummary;
  };
  summary: HostSummary;
  latest: LatestMetrics;
  processes: ProcessItem[];
  gpu_processes: GpuProcess[];
}

export interface MemoryBreakdown {
  ts: number | null;
  total: number;
  system: number;
  items: { name: string; mem: number; percent: number; instances: number }[];
}

export interface AdminHost extends HostSummary {
  token_prefix: string;
  created_at: number;
  approved_at: number | null;
  note: string;
  address: string;
  arch: string;
}

export interface Settings {
  site_name: string;
  report_interval_sec: number;
  offline_after_sec: number;
  sample_interval_sec: number;
  retention_days: number;
  auto_approve: boolean;
  require_enrollment_key: boolean;
  enrollment_key: string;
  cpu_busy_threshold: number;
  gpu_busy_threshold: number;
  mem_busy_threshold: number;
  idle_window_min: number;
  agent_api_enabled: boolean;
  default_range: string;
  spark_points: number;
}

export interface ApiKey {
  id: string;
  name: string;
  prefix: string;
  created_at: number;
  last_used_at: number | null;
  enabled: boolean;
}

export interface AuditLog {
  id: number;
  ts: number;
  actor: string;
  action: string;
  target: string;
  detail: string;
}

export interface SessionInfo {
  authenticated: boolean;
  username: string | null;
  site_name: string;
  must_change_password: boolean;
  version: string;
}
