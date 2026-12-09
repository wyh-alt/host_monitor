import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Archive,
  Braces,
  Database,
  ExternalLink,
  Eye,
  EyeOff,
  Gauge,
  Globe2,
  LockKeyhole,
  RefreshCw,
  Shuffle,
  UserCheck
} from "lucide-react";
import { api } from "../../shared/api";
import { Field, Panel } from "../../shared/components";
import { formatBytes, formatDuration } from "../../shared/format";
import type { Settings } from "../../shared/types";
import { errorMessage, useToast } from "../lib/context";
import { CopyButton, IconButton, LoadingBlock, PageHeader } from "../components/ui";
import { PasswordForm } from "../components/PasswordForm";

type NumericKey =
  | "report_interval_sec"
  | "offline_after_sec"
  | "sample_interval_sec"
  | "cpu_busy_threshold"
  | "gpu_busy_threshold"
  | "mem_busy_threshold"
  | "idle_window_min"
  | "retention_days";

interface NumericRule {
  key: NumericKey;
  label: string;
  hint: string;
  min: number;
  max: number;
  unit: string;
}

const COLLECTION_RULES: NumericRule[] = [
  { key: "report_interval_sec", label: "上报间隔", hint: "被控端上报心跳与指标的间隔。", min: 1, max: 120, unit: "秒" },
  { key: "offline_after_sec", label: "离线判定", hint: "超过该时长未上报即标记为离线。", min: 10, max: 3600, unit: "秒" },
  { key: "sample_interval_sec", label: "样本落库间隔", hint: "时序样本写入数据库的间隔。", min: 5, max: 600, unit: "秒" }
];

const THRESHOLD_RULES: NumericRule[] = [
  { key: "cpu_busy_threshold", label: "CPU 繁忙阈值", hint: "CPU 使用率达到该值即视为繁忙。", min: 1, max: 100, unit: "%" },
  { key: "gpu_busy_threshold", label: "GPU 繁忙阈值", hint: "GPU 平均利用率达到该值即视为繁忙。", min: 1, max: 100, unit: "%" },
  { key: "mem_busy_threshold", label: "内存繁忙阈值", hint: "内存占用率达到该值即视为繁忙。", min: 1, max: 100, unit: "%" },
  { key: "idle_window_min", label: "空闲窗口", hint: "连续多久未达到繁忙阈值才视为空闲；用于过滤周期性高峰。", min: 1, max: 1440, unit: "分钟" }
];

const RETENTION_RULES: NumericRule[] = [
  { key: "retention_days", label: "数据保留天数", hint: "超过保留期的时序样本会被定期清理。", min: 1, max: 365, unit: "天" }
];

const NUMBER_RULES = [...COLLECTION_RULES, ...THRESHOLD_RULES, ...RETENTION_RULES];

const EDITABLE_KEYS = [
  "site_name",
  "report_interval_sec",
  "offline_after_sec",
  "sample_interval_sec",
  "retention_days",
  "auto_approve",
  "require_enrollment_key",
  "enrollment_key",
  "cpu_busy_threshold",
  "gpu_busy_threshold",
  "mem_busy_threshold",
  "idle_window_min",
  "agent_api_enabled"
] as const;

interface ServerStats {
  db_size: number;
  samples: number;
  hosts: number;
  events: number;
  version: string;
  build?: string;
  uptime: number;
  server_time: number;
  port: number;
}

function validate(settings: Settings): string {
  if (!settings.site_name.trim()) return "站点名称不能为空";
  for (const rule of NUMBER_RULES) {
    const value = settings[rule.key];
    if (!Number.isInteger(value) || value < rule.min || value > rule.max) {
      return `${rule.label}需为 ${rule.min}–${rule.max} 之间的整数`;
    }
  }
  if (settings.require_enrollment_key && !settings.enrollment_key.trim()) {
    return "已启用注册码校验，请填写注册码";
  }
  return "";
}

function NumericField({
  rule,
  draft,
  disabled,
  onChange
}: {
  rule: NumericRule;
  draft: Settings;
  disabled: boolean;
  onChange: (key: NumericKey, value: number) => void;
}) {
  return (
    <Field
      label={rule.label}
      hint={`${rule.hint} 范围 ${rule.min}–${rule.max}${rule.unit === "%" ? "%" : ` ${rule.unit}`}`}
    >
      <div className="input-unit">
        <input
          className="input"
          type="number"
          min={rule.min}
          max={rule.max}
          step={1}
          value={draft[rule.key]}
          onChange={(event) => {
            const parsed = Number.parseInt(event.target.value, 10);
            onChange(rule.key, Number.isNaN(parsed) ? 0 : parsed);
          }}
          disabled={disabled}
        />
        <span>{rule.unit}</span>
      </div>
    </Field>
  );
}

export function SettingsPage() {
  const toast = useToast();
  const [base, setBase] = useState<Settings | null>(null);
  const [draft, setDraft] = useState<Settings | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [stats, setStats] = useState<ServerStats | null>(null);
  const [statsLoading, setStatsLoading] = useState(true);

  const loadSettings = useCallback(async (showLoading = true) => {
    if (showLoading) setLoading(true);
    try {
      const data = await api.admin.settings();
      setBase(data);
      setDraft(data);
      setLoadError("");
    } catch (err) {
      setLoadError(errorMessage(err));
    } finally {
      if (showLoading) setLoading(false);
    }
  }, []);

  const loadStats = useCallback(async () => {
    setStatsLoading(true);
    try {
      const data = await api.admin.stats();
      setStats(data);
    } catch {
      /* 服务状态失败不阻塞设置编辑 */
    } finally {
      setStatsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSettings();
  }, [loadSettings]);

  useEffect(() => {
    void loadStats();
  }, [loadStats]);

  function update<K extends keyof Settings>(key: K, value: Settings[K]) {
    setDraft((prev) => (prev ? { ...prev, [key]: value } : prev));
    if (saveError) setSaveError("");
  }

  const dirty = useMemo(() => {
    if (!base || !draft) return false;
    return EDITABLE_KEYS.some((key) => base[key] !== draft[key]);
  }, [base, draft]);

  function resetDraft() {
    if (!base) return;
    setDraft(base);
    setSaveError("");
  }

  async function save() {
    if (!draft || saving) return;
    const message = validate(draft);
    if (message) {
      setSaveError(message);
      return;
    }
    setSaving(true);
    setSaveError("");
    try {
      const next = await api.admin.saveSettings({
        site_name: draft.site_name.trim(),
        report_interval_sec: draft.report_interval_sec,
        offline_after_sec: draft.offline_after_sec,
        sample_interval_sec: draft.sample_interval_sec,
        retention_days: draft.retention_days,
        auto_approve: draft.auto_approve,
        require_enrollment_key: draft.require_enrollment_key,
        enrollment_key: draft.enrollment_key.trim(),
        cpu_busy_threshold: draft.cpu_busy_threshold,
        gpu_busy_threshold: draft.gpu_busy_threshold,
        mem_busy_threshold: draft.mem_busy_threshold,
        idle_window_min: draft.idle_window_min,
        agent_api_enabled: draft.agent_api_enabled
      });
      setBase(next);
      setDraft(next);
      toast.push("设置已保存", "ok");
    } catch (err) {
      setSaveError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  function generateEnrollmentKey() {
    const bytes = new Uint8Array(16);
    crypto.getRandomValues(bytes);
    const hex = Array.from(bytes)
      .map((byte) => byte.toString(16).padStart(2, "0"))
      .join("");
    update("enrollment_key", hex);
    setShowKey(true);
  }

  async function refreshAll() {
    await Promise.all([loadSettings(false), loadStats()]);
  }

  return (
    <>
      <PageHeader
        title="系统设置"
        subtitle="调整采集、审批、API 与数据保留策略"
        actions={
          <button type="button" className="btn btn--sm" onClick={() => void refreshAll()} disabled={loading}>
            <RefreshCw size={13} strokeWidth={1.6} />
            {loading ? "刷新中…" : "刷新"}
          </button>
        }
      />

      <div className="admin-page admin-page--settings">
        {loadError ? (
          <div className="banner banner--crit admin-error-banner">
            <span>{loadError}</span>
            <button type="button" className="btn btn--sm" onClick={() => void loadSettings()}>
              重试
            </button>
          </div>
        ) : null}

        {loading && !draft ? (
          <LoadingBlock label="正在加载系统设置…" minHeight={280} />
        ) : draft ? (
          <div className="settings-layout">
            <div className="settings-main">
              <Panel title="站点" icon={<Globe2 size={14} strokeWidth={1.6} />}>
                <p className="panel-desc">显示在监控总览与管理端中的站点名称。</p>
                <Field label="站点名称" hint="最多 80 个字符。">
                  <input
                    className="input"
                    value={draft.site_name}
                    maxLength={80}
                    onChange={(event) => update("site_name", event.target.value)}
                    disabled={saving}
                  />
                </Field>
              </Panel>

              <Panel title="采集与判定" icon={<Gauge size={14} strokeWidth={1.6} />}>
                <p className="panel-desc">控制被控端上报节奏、离线判定、繁忙阈值与空闲窗口，保存后对新上报生效。</p>
                <div className="settings-grid settings-grid--3">
                  {COLLECTION_RULES.map((rule) => (
                    <NumericField
                      key={rule.key}
                      rule={rule}
                      draft={draft}
                      disabled={saving}
                      onChange={(key, value) => update(key, value)}
                    />
                  ))}
                </div>
                <div className="settings-divider" />
                <div className="settings-grid settings-grid--3">
                  {THRESHOLD_RULES.map((rule) => (
                    <NumericField
                      key={rule.key}
                      rule={rule}
                      draft={draft}
                      disabled={saving}
                      onChange={(key, value) => update(key, value)}
                    />
                  ))}
                </div>
              </Panel>

              <Panel title="注册与审批" icon={<UserCheck size={14} strokeWidth={1.6} />}>
                <p className="panel-desc">新主机注册时的审批策略与注册码校验。</p>
                <div className="setting-row">
                  <div>
                    <div className="setting-row__title">自动审批</div>
                    <div className="setting-row__hint">开启后，新注册主机会立即纳入监控；关闭则需在「注册审批」中手动通过。</div>
                  </div>
                  <label className="switch">
                    <input
                      type="checkbox"
                      checked={draft.auto_approve}
                      onChange={(event) => update("auto_approve", event.target.checked)}
                      disabled={saving}
                    />
                    <span className="track" />
                  </label>
                </div>
                <div className="setting-row">
                  <div>
                    <div className="setting-row__title">要求注册码</div>
                    <div className="setting-row__hint">开启后，被控端必须携带正确的注册码才能登记。</div>
                  </div>
                  <label className="switch">
                    <input
                      type="checkbox"
                      checked={draft.require_enrollment_key}
                      onChange={(event) => update("require_enrollment_key", event.target.checked)}
                      disabled={saving}
                    />
                    <span className="track" />
                  </label>
                </div>
                <div className="field enrollment-field">
                  <span>注册码</span>
                  <div className="key-row">
                    <input
                      className="input input--mono"
                      type={showKey ? "text" : "password"}
                      value={draft.enrollment_key}
                      maxLength={64}
                      placeholder="未设置"
                      onChange={(event) => update("enrollment_key", event.target.value)}
                      disabled={saving}
                    />
                    <IconButton
                      label={showKey ? "隐藏注册码" : "显示注册码"}
                      onClick={() => setShowKey((value) => !value)}
                      disabled={saving}
                    >
                      {showKey ? <EyeOff size={14} strokeWidth={1.6} /> : <Eye size={14} strokeWidth={1.6} />}
                    </IconButton>
                    <CopyButton text={draft.enrollment_key} label="复制注册码" iconOnly />
                    <button type="button" className="btn btn--sm" onClick={generateEnrollmentKey} disabled={saving}>
                      <Shuffle size={13} strokeWidth={1.6} />
                      随机生成
                    </button>
                  </div>
                  <span className="hint">32 位十六进制字符串；仅在「要求注册码」开启时使用。</span>
                </div>
              </Panel>

              <Panel title="Agent API" icon={<Braces size={14} strokeWidth={1.6} />}>
                <p className="panel-desc">供 AI Agent 与自动化脚本读取主机状态的只读接口。</p>
                <div className="setting-row">
                  <div>
                    <div className="setting-row__title">启用只读 API</div>
                    <div className="setting-row__hint">
                      开启后可通过 <code className="mono">/api/v1/*</code> 与 <code className="mono">X-Api-Key</code> 读取
                      主机状态；关闭后所有 Agent API 请求返回 403。
                    </div>
                  </div>
                  <label className="switch">
                    <input
                      type="checkbox"
                      checked={draft.agent_api_enabled}
                      onChange={(event) => update("agent_api_enabled", event.target.checked)}
                      disabled={saving}
                    />
                    <span className="track" />
                  </label>
                </div>
                <div className="api-foot">
                  <a className="text-link" href="/api/v1/meta" target="_blank" rel="noreferrer">
                    查看能力清单
                    <ExternalLink size={12} strokeWidth={1.6} />
                  </a>
                  <span className="dim">
                    该地址需在请求头携带有效 X-Api-Key，直接在浏览器打开会返回 401；密钥可在「API 密钥」页创建。
                  </span>
                </div>
              </Panel>

              <Panel title="数据保留" icon={<Archive size={14} strokeWidth={1.6} />}>
                <p className="panel-desc">时序样本超过保留天数后会被定期清理，事件与审计日志另有保留策略。</p>
                <div className="settings-grid">
                  {RETENTION_RULES.map((rule) => (
                    <NumericField
                      key={rule.key}
                      rule={rule}
                      draft={draft}
                      disabled={saving}
                      onChange={(key, value) => update(key, value)}
                    />
                  ))}
                </div>
              </Panel>
            </div>

            <aside className="settings-side">
              <Panel
                title="服务状态"
                icon={<Database size={14} strokeWidth={1.6} />}
                actions={
                  <IconButton label="刷新服务状态" onClick={() => void loadStats()} disabled={statsLoading}>
                    <RefreshCw size={13} strokeWidth={1.6} />
                  </IconButton>
                }
              >
                {stats ? (
                  <div className="stat-list">
                    <div className="stat-row">
                      <span className="stat-row__label">数据库大小</span>
                      <span className="stat-row__value">{formatBytes(stats.db_size)}</span>
                    </div>
                    <div className="stat-row">
                      <span className="stat-row__label">样本数</span>
                      <span className="stat-row__value">{stats.samples.toLocaleString("zh-CN")}</span>
                    </div>
                    <div className="stat-row">
                      <span className="stat-row__label">主机数</span>
                      <span className="stat-row__value">{stats.hosts}</span>
                    </div>
                    <div className="stat-row">
                      <span className="stat-row__label">运行时长</span>
                      <span className="stat-row__value">{formatDuration(stats.uptime)}</span>
                    </div>
                    <div className="stat-row">
                      <span className="stat-row__label">版本</span>
                      <span className="stat-row__value">{stats.version}{stats.build ? ` · ${stats.build}` : ""}</span>
                    </div>
                    <div className="stat-row">
                      <span className="stat-row__label">端口</span>
                      <span className="stat-row__value">{stats.port}</span>
                    </div>
                  </div>
                ) : (
                  <LoadingBlock label={statsLoading ? "正在读取服务状态…" : "服务状态不可用"} minHeight={140} />
                )}
              </Panel>

              <Panel title="修改密码" icon={<LockKeyhole size={14} strokeWidth={1.6} />}>
                <p className="panel-desc">修改后其他已登录会话需要使用新密码重新登录。</p>
                <PasswordForm />
              </Panel>
            </aside>
          </div>
        ) : null}

        {draft && base ? (
          <div className="settings-savebar">
            <div className="settings-savebar__inner">
              <div className={`settings-savebar__status ${dirty ? "is-dirty" : ""}`}>
                <i className={`dot ${dirty ? "dot--busy" : "dot--online"}`} />
                <span>{dirty ? "有未保存的修改" : "所有修改已保存"}</span>
                {saveError ? <span className="settings-savebar__error">{saveError}</span> : null}
              </div>
              <div className="row">
                <button type="button" className="btn btn--sm" onClick={resetDraft} disabled={!dirty || saving}>
                  撤销
                </button>
                <button type="button" className="btn btn--primary btn--sm" onClick={() => void save()} disabled={!dirty || saving}>
                  {saving ? "保存中…" : "保存设置"}
                </button>
              </div>
            </div>
          </div>
        ) : null}
      </div>
    </>
  );
}
