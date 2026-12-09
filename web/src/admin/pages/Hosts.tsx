import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import {
  AlertTriangle,
  Check,
  KeyRound,
  Pencil,
  Power,
  PowerOff,
  RefreshCw,
  Search,
  Trash2,
  X
} from "lucide-react";
import { api } from "../../shared/api";
import { EmptyState, Field, Meter, Panel, StateBadge, Tag } from "../../shared/components";
import { EMPTY, formatDateTime, formatPercent, metricTone, timeAgo } from "../../shared/format";
import type { AdminHost } from "../../shared/types";
import { errorMessage, useAuth, useToast } from "../lib/context";
import { ConfirmDialog, CopyButton, ErrorText, IconButton, LoadingBlock, Modal, PageHeader } from "../components/ui";

type Filter = "all" | "online" | "offline" | "pending" | "disabled";

const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "全部" },
  { key: "online", label: "在线" },
  { key: "offline", label: "离线" },
  { key: "pending", label: "待审批" },
  { key: "disabled", label: "已禁用" }
];

function matchFilter(host: AdminHost, filter: Filter): boolean {
  switch (filter) {
    case "online":
      return host.status === "approved" && host.state === "online";
    case "offline":
      return host.status === "approved" && host.state === "offline";
    case "pending":
      return host.status === "pending";
    case "disabled":
      return host.status === "disabled";
    default:
      return true;
  }
}

function HostMetrics({ host }: { host: AdminHost }) {
  const items = [
    { label: "CPU", value: host.cpu.percent },
    { label: "GPU", value: host.gpu_util },
    { label: "内存", value: host.memory.percent }
  ];
  return (
    <div className="metrics">
      {items.map((item) => (
        <div className="metrics__item" key={item.label}>
          <div className="metrics__top">
            <span>{item.label}</span>
            <span className="metrics__val">{formatPercent(item.value, 0)}</span>
          </div>
          <Meter value={item.value} tone={metricTone(item.value)} height={4} />
        </div>
      ))}
    </div>
  );
}

export function HostsPage() {
  const { refreshPending } = useAuth();
  const toast = useToast();
  const [hosts, setHosts] = useState<AdminHost[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [now, setNow] = useState(() => Date.now() / 1000);
  const [busy, setBusy] = useState<string | null>(null);
  const [editTarget, setEditTarget] = useState<AdminHost | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<AdminHost | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [resetTarget, setResetTarget] = useState<AdminHost | null>(null);
  const [resetting, setResetting] = useState(false);
  const [tokenResult, setTokenResult] = useState<{ host: AdminHost; token: string; message: string } | null>(null);

  const load = useCallback(async (showLoading = true) => {
    if (showLoading) setLoading(true);
    try {
      const data = await api.admin.hosts("all");
      setHosts(data.hosts);
      setLoadError("");
    } catch (err) {
      setLoadError(errorMessage(err));
    } finally {
      if (showLoading) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now() / 1000), 30_000);
    return () => window.clearInterval(timer);
  }, []);

  const counts = useMemo(() => {
    const result: Record<Filter, number> = { all: hosts.length, online: 0, offline: 0, pending: 0, disabled: 0 };
    for (const host of hosts) {
      if (host.status === "pending") result.pending += 1;
      else if (host.status === "disabled") result.disabled += 1;
      else if (host.state === "online") result.online += 1;
      else result.offline += 1;
    }
    return result;
  }, [hosts]);

  const filtered = useMemo(() => {
    const keyword = query.trim().toLowerCase();
    return hosts.filter((host) => {
      if (!matchFilter(host, filter)) return false;
      if (!keyword) return true;
      const haystack = [host.display_name, host.hostname, host.owner, host.ip, host.group, ...host.tags]
        .join(" ")
        .toLowerCase();
      return haystack.includes(keyword);
    });
  }, [hosts, filter, query]);

  async function rowAction(key: string, action: () => Promise<unknown>, success?: string) {
    if (busy) return;
    setBusy(key);
    try {
      await action();
      if (success) toast.push(success, "ok");
      await load(false);
      await refreshPending();
    } catch (err) {
      toast.push(errorMessage(err), "error");
    } finally {
      setBusy(null);
    }
  }

  function approveHost(host: AdminHost) {
    void rowAction(
      `${host.id}:approve`,
      () => api.admin.approveHost(host.id),
      `已通过「${host.display_name}」的审批`
    );
  }

  function toggleHost(host: AdminHost) {
    const disabling = host.status !== "disabled";
    void rowAction(
      `${host.id}:toggle`,
      () => (disabling ? api.admin.disableHost(host.id) : api.admin.enableHost(host.id)),
      disabling ? `已禁用「${host.display_name}」` : `已启用「${host.display_name}」`
    );
  }

  async function confirmDelete() {
    if (!deleteTarget || deleting) return;
    setDeleting(true);
    try {
      await api.admin.deleteHost(deleteTarget.id);
      toast.push(`已删除主机「${deleteTarget.display_name}」`, "ok");
      setDeleteTarget(null);
      await load(false);
      await refreshPending();
    } catch (err) {
      toast.push(errorMessage(err), "error");
    } finally {
      setDeleting(false);
    }
  }

  async function confirmReset() {
    if (!resetTarget || resetting) return;
    setResetting(true);
    try {
      const result = await api.admin.resetToken(resetTarget.id);
      setTokenResult({ host: resetTarget, token: result.agent_token, message: result.message });
      setResetTarget(null);
      toast.push("接入令牌已重置，主机转为待审批", "ok");
      await load(false);
      await refreshPending();
    } catch (err) {
      toast.push(errorMessage(err), "error");
    } finally {
      setResetting(false);
    }
  }

  function clearFilters() {
    setFilter("all");
    setQuery("");
  }

  const emptyAction: ReactNode =
    filter !== "all" || query ? (
      <button type="button" className="btn btn--sm" onClick={clearFilters}>
        清除筛选
      </button>
    ) : (
      <button type="button" className="btn btn--sm" onClick={() => void load()}>
        刷新列表
      </button>
    );

  return (
    <>
      <PageHeader
        title="主机管理"
        subtitle="审批、分组与维护接入监控的主机"
        actions={
          <button type="button" className="btn btn--sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw size={13} strokeWidth={1.6} />
            {loading ? "刷新中…" : "刷新"}
          </button>
        }
      />

      <div className="admin-page">
        <div className="admin-toolbar">
          <div className="ftabs" role="tablist" aria-label="主机筛选">
            {FILTERS.map((item) => (
              <button
                key={item.key}
                type="button"
                role="tab"
                aria-selected={filter === item.key}
                className={`ftab ${filter === item.key ? "active" : ""}`}
                onClick={() => setFilter(item.key)}
              >
                {item.label}
                <span className="ftab__count">{counts[item.key]}</span>
              </button>
            ))}
          </div>
          <div className="admin-search">
            <Search size={13} strokeWidth={1.6} />
            <input
              className="input"
              value={query}
              placeholder="搜索名称 / 主机名 / 负责人 / IP / 分组"
              onChange={(event) => setQuery(event.target.value)}
              aria-label="搜索主机"
            />
            {query ? (
              <button type="button" className="admin-search__clear" title="清空搜索" onClick={() => setQuery("")}>
                <X size={12} strokeWidth={1.6} />
              </button>
            ) : null}
          </div>
        </div>

        {loadError ? (
          <div className="banner banner--crit admin-error-banner">
            <AlertTriangle size={14} strokeWidth={1.6} />
            <span>{loadError}</span>
            <button type="button" className="btn btn--sm" onClick={() => void load()}>
              重试
            </button>
          </div>
        ) : null}

        <Panel flush className="admin-table-panel">
          {loading && hosts.length === 0 ? (
            <LoadingBlock label="正在加载主机列表…" />
          ) : (
            <div className="table-scroll">
              <table className="table admin-table admin-table--hosts">
                <thead>
                  <tr>
                    <th style={{ width: 82 }}>状态</th>
                    <th style={{ minWidth: 170 }}>主机</th>
                    <th style={{ width: 92 }}>分组</th>
                    <th style={{ width: 80 }}>负责人</th>
                    <th style={{ width: 112 }}>IP</th>
                    <th style={{ width: 196 }}>CPU / GPU / 内存</th>
                    <th style={{ width: 90 }}>最近上报</th>
                    <th style={{ width: 156, textAlign: "right" }}>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.length === 0 ? (
                    <tr className="admin-empty-row">
                      <td colSpan={8}>
                        <EmptyState
                          icon={<Search size={20} strokeWidth={1.4} />}
                          title={query || filter !== "all" ? "没有符合条件的主机" : "暂无已登记主机"}
                          hint={
                            query || filter !== "all"
                              ? "尝试调整筛选条件或清空搜索关键字。"
                              : "主机安装 Agent 并完成注册后，会出现在这里。"
                          }
                        />
                        <div className="admin-empty-action">{emptyAction}</div>
                      </td>
                    </tr>
                  ) : (
                    filtered.map((host) => {
                      const rowBusy = busy?.startsWith(`${host.id}:`) ?? false;
                      return (
                        <tr key={host.id}>
                          <td>
                            <StateBadge state={host.state} status={host.status} busy={host.busy} idle={host.idle} />
                          </td>
                          <td>
                            <div className="host-cell">
                              <span className="host-cell__name truncate" title={host.display_name}>
                                {host.display_name}
                              </span>
                              <span className="host-cell__host truncate" title={host.hostname}>
                                {host.hostname}
                              </span>
                            </div>
                          </td>
                          <td>
                            {host.group ? <Tag tone="group">{host.group}</Tag> : <span className="dim">{EMPTY}</span>}
                          </td>
                          <td className="muted">{host.owner || EMPTY}</td>
                          <td className="mono admin-ip">{host.ip || EMPTY}</td>
                          <td>
                            <HostMetrics host={host} />
                          </td>
                          <td className="muted admin-nowrap">{timeAgo(host.last_seen, now)}</td>
                          <td>
                            <div className="row-actions">
                              <IconButton
                                label="编辑主机"
                                onClick={() => setEditTarget(host)}
                                disabled={rowBusy}
                              >
                                <Pencil size={14} strokeWidth={1.6} />
                              </IconButton>
                              {host.status === "pending" ? (
                                <IconButton
                                  label="通过审批"
                                  onClick={() => approveHost(host)}
                                  disabled={rowBusy}
                                >
                                  <Check size={14} strokeWidth={1.8} />
                                </IconButton>
                              ) : null}
                              {host.status === "pending" ? (
                                <IconButton label="禁用主机" onClick={() => toggleHost(host)} disabled={rowBusy}>
                                  <PowerOff size={14} strokeWidth={1.6} />
                                </IconButton>
                              ) : (
                                <IconButton
                                  label={host.status === "disabled" ? "启用主机" : "禁用主机"}
                                  onClick={() => toggleHost(host)}
                                  disabled={rowBusy}
                                >
                                  {host.status === "disabled" ? (
                                    <Power size={14} strokeWidth={1.6} />
                                  ) : (
                                    <PowerOff size={14} strokeWidth={1.6} />
                                  )}
                                </IconButton>
                              )}
                              <IconButton
                                label="重置接入令牌"
                                onClick={() => setResetTarget(host)}
                                disabled={rowBusy}
                              >
                                <KeyRound size={14} strokeWidth={1.6} />
                              </IconButton>
                              <IconButton
                                label="删除主机"
                                danger
                                onClick={() => setDeleteTarget(host)}
                                disabled={rowBusy}
                              >
                                <Trash2 size={14} strokeWidth={1.6} />
                              </IconButton>
                            </div>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      </div>

      {editTarget ? (
        <EditHostDialog
          host={editTarget}
          onClose={() => setEditTarget(null)}
          onSaved={(message) => {
            setEditTarget(null);
            toast.push(message, "ok");
            void load(false);
          }}
        />
      ) : null}

      {deleteTarget ? (
        <ConfirmDialog
          title="删除主机"
          danger
          confirmLabel="删除主机"
          loading={deleting}
          onConfirm={() => void confirmDelete()}
          onCancel={() => {
            if (!deleting) setDeleteTarget(null);
          }}
        >
          <p>
            即将删除主机 <strong className="mono">{deleteTarget.display_name}</strong>（
            {deleteTarget.hostname}）及其全部历史样本数据。
          </p>
          <p className="confirm-warning">此操作不可撤销。若只是暂时停用，请改用「禁用」。</p>
        </ConfirmDialog>
      ) : null}

      {resetTarget ? (
        <ConfirmDialog
          title="重置接入令牌"
          confirmLabel="重置令牌"
          loading={resetting}
          onConfirm={() => void confirmReset()}
          onCancel={() => {
            if (!resetting) setResetTarget(null);
          }}
        >
          <p>
            重置后，主机 <strong className="mono">{resetTarget.display_name}</strong> 的旧 Token
            立即失效，并转为「待审批」。
          </p>
          <p className="confirm-warning">新 Token 只显示一次，请复制后更新被控端配置。</p>
        </ConfirmDialog>
      ) : null}

      {tokenResult ? (
        <Modal
          title="新的接入令牌"
          subtitle={tokenResult.host.hostname}
          width={520}
          onClose={() => setTokenResult(null)}
          footer={
            <>
              <CopyButton text={tokenResult.token} label="复制 Token" />
              <button type="button" className="btn btn--primary" onClick={() => setTokenResult(null)}>
                我已保存
              </button>
            </>
          }
        >
          <div className="banner banner--warn admin-inline-banner">
            <AlertTriangle size={14} strokeWidth={1.6} />
            <span>令牌仅显示一次，关闭后无法再次查看。主机将转为待审批状态。</span>
          </div>
          <div className="token-box mono">{tokenResult.token}</div>
          <p className="panel-desc">{tokenResult.message}</p>
        </Modal>
      ) : null}
    </>
  );
}

/* ------------------------------------------------------------------ 编辑弹窗 */

function EditHostDialog({
  host,
  onClose,
  onSaved
}: {
  host: AdminHost;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const [displayName, setDisplayName] = useState(host.display_name);
  const [group, setGroup] = useState(host.group);
  const [owner, setOwner] = useState(host.owner);
  const [note, setNote] = useState(host.note ?? "");
  const [tags, setTags] = useState(host.tags.join(", "));
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (saving) return;
    const name = displayName.trim();
    if (!name) {
      setError("显示名不能为空");
      return;
    }
    setSaving(true);
    setError("");
    try {
      await api.admin.updateHost(host.id, {
        display_name: name,
        group: group.trim(),
        owner: owner.trim(),
        note: note.trim(),
        tags: tags
          .split(/[,，]/)
          .map((item) => item.trim())
          .filter(Boolean)
      });
      onSaved(`已更新主机「${name}」`);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal
      title="编辑主机"
      subtitle={host.hostname}
      width={520}
      onClose={() => {
        if (!saving) onClose();
      }}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose} disabled={saving}>
            取消
          </button>
          <button type="submit" form="host-edit-form" className="btn btn--primary" disabled={saving}>
            {saving ? "保存中…" : "保存"}
          </button>
        </>
      }
    >
      <div className="host-meta-strip mono">
        <span>{host.hostname}</span>
        <span>{host.ip || EMPTY}</span>
        <span className="dim">登记于 {formatDateTime(host.created_at)}</span>
      </div>
      <form id="host-edit-form" className="form-stack" onSubmit={submit}>
        <Field label="显示名">
          <input
            className="input"
            value={displayName}
            maxLength={64}
            onChange={(event) => {
              setDisplayName(event.target.value);
              if (error) setError("");
            }}
            disabled={saving}
            autoFocus
          />
        </Field>
        <div className="form-grid">
          <Field label="分组">
            <input
              className="input"
              value={group}
              maxLength={40}
              onChange={(event) => setGroup(event.target.value)}
              disabled={saving}
            />
          </Field>
          <Field label="负责人">
            <input
              className="input"
              value={owner}
              maxLength={40}
              onChange={(event) => setOwner(event.target.value)}
              disabled={saving}
            />
          </Field>
        </div>
        <Field label="备注">
          <textarea
            className="input input--area"
            value={note}
            maxLength={200}
            rows={3}
            onChange={(event) => setNote(event.target.value)}
            disabled={saving}
          />
        </Field>
        <Field label="标签" hint="多个标签用逗号分隔，最多 12 个。">
          <input
            className="input"
            value={tags}
            onChange={(event) => setTags(event.target.value)}
            disabled={saving}
            placeholder="渲染, 夜间任务"
          />
        </Field>
        <ErrorText>{error}</ErrorText>
      </form>
    </Modal>
  );
}
