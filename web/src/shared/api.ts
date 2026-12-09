import type {
  AdminHost,
  ApiKey,
  AuditLog,
  FleetSeries,
  HostDetail,
  HostSummary,
  MemoryBreakdown,
  Overview,
  SeriesResponse,
  SessionInfo,
  Settings
} from "./types";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

type RequestOptions = {
  method?: string;
  body?: unknown;
  admin?: boolean;
  signal?: AbortSignal;
};

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.admin && options.method && options.method !== "GET") {
    headers["X-Requested-With"] = "hwm";
  }
  const response = await fetch(path, {
    method: options.method ?? "GET",
    headers,
    credentials: "same-origin",
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options.signal
  });
  if (!response.ok) {
    let code = "http_error";
    let message = `请求失败（${response.status}）`;
    try {
      const data = await response.json();
      if (data?.error) {
        code = data.error.code ?? code;
        message = data.error.message ?? message;
      }
    } catch {
      /* 非 JSON 响应 */
    }
    throw new ApiError(response.status, code, message);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

const qs = (params: Record<string, string | number | boolean | undefined | null>) => {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  });
  const text = search.toString();
  return text ? `?${text}` : "";
};

export const api = {
  overview: () => request<Overview>("/api/overview"),
  hosts: (params: { status?: string; group?: string; q?: string; sort?: string; order?: string } = {}) =>
    request<{ hosts: HostSummary[]; generated_at: number }>(`/api/hosts${qs(params)}`),
  host: (id: string) => request<HostDetail>(`/api/hosts/${encodeURIComponent(id)}`),
  series: (id: string, range: string) =>
    request<SeriesResponse>(`/api/hosts/${encodeURIComponent(id)}/series${qs({ range })}`),
  fleetSeries: (range: string, metric: string, hostIds?: string[]) =>
    request<FleetSeries>(`/api/fleet/series${qs({ range, metric, host_ids: hostIds?.join(",") })}`),
  processes: (id: string, limit = 30, sort = "cpu") =>
    request<{ ts: number | null; processes: any[]; by_name: any[] }>(
      `/api/hosts/${encodeURIComponent(id)}/processes${qs({ limit, sort })}`
    ),
  memoryBreakdown: (id: string) =>
    request<MemoryBreakdown>(`/api/hosts/${encodeURIComponent(id)}/memory-breakdown`),
  events: (limit = 30) => request<{ events: any[] }>(`/api/events${qs({ limit })}`),

  admin: {
    session: () => request<SessionInfo>("/api/admin/session"),
    login: (password: string) =>
      request<{ ok: boolean; must_change_password: boolean }>("/api/admin/login", {
        method: "POST",
        body: { password }
      }),
    logout: () => request<{ ok: boolean }>("/api/admin/logout", { method: "POST" }),
    changePassword: (current: string, next: string) =>
      request<{ ok: boolean }>("/api/admin/password", {
        method: "POST",
        body: { current, next },
        admin: true
      }),
    hosts: (status = "all") =>
      request<{ hosts: AdminHost[]; generated_at: number }>(`/api/admin/hosts${qs({ status })}`),
    updateHost: (id: string, patch: Partial<AdminHost> & { group?: string; tags?: string[] }) =>
      request<{ ok: boolean }>(`/api/admin/hosts/${id}`, { method: "PATCH", body: patch, admin: true }),
    approveHost: (id: string) =>
      request<{ ok: boolean }>(`/api/admin/hosts/${id}/approve`, { method: "POST", admin: true }),
    disableHost: (id: string) =>
      request<{ ok: boolean }>(`/api/admin/hosts/${id}/disable`, { method: "POST", admin: true }),
    enableHost: (id: string) =>
      request<{ ok: boolean }>(`/api/admin/hosts/${id}/enable`, { method: "POST", admin: true }),
    resetToken: (id: string) =>
      request<{ ok: boolean; agent_token: string; message: string }>(
        `/api/admin/hosts/${id}/reset-token`,
        { method: "POST", admin: true }
      ),
    deleteHost: (id: string) =>
      request<{ ok: boolean }>(`/api/admin/hosts/${id}`, { method: "DELETE", admin: true }),
    settings: () => request<Settings>("/api/admin/settings"),
    saveSettings: (patch: Partial<Settings>) =>
      request<Settings>("/api/admin/settings", { method: "PUT", body: patch, admin: true }),
    keys: () => request<{ keys: ApiKey[] }>("/api/admin/api-keys"),
    createKey: (name: string) =>
      request<{ id: string; name: string; key: string; prefix: string }>("/api/admin/api-keys", {
        method: "POST",
        body: { name },
        admin: true
      }),
    deleteKey: (id: string) =>
      request<{ ok: boolean }>(`/api/admin/api-keys/${id}`, { method: "DELETE", admin: true }),
    audit: (limit = 100) => request<{ logs: AuditLog[] }>(`/api/admin/audit${qs({ limit })}`),
    stats: () =>
      request<{
        db_size: number;
        samples: number;
        hosts: number;
        events: number;
        version: string;
        uptime: number;
        server_time: number;
        port: number;
      }>("/api/admin/stats")
  }
};
