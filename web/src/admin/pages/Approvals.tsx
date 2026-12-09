import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, Check, ClipboardCheck, RefreshCw, ShieldX } from "lucide-react";
import { api } from "../../shared/api";
import { EmptyState, Panel, Tag } from "../../shared/components";
import { EMPTY, formatDateTime, shortGpuName } from "../../shared/format";
import type { AdminHost } from "../../shared/types";
import { errorMessage, useAuth, useToast } from "../lib/context";
import { ConfirmDialog, LoadingBlock, PageHeader } from "../components/ui";

function gpuSummary(host: AdminHost): string {
  if (!host.gpus.length) return "无 GPU";
  const counts = new Map<string, number>();
  for (const gpu of host.gpus) {
    const name = shortGpuName(gpu.name) || "未知型号";
    counts.set(name, (counts.get(name) ?? 0) + 1);
  }
  return [...counts.entries()].map(([name, count]) => `${name} ×${count}`).join(" / ");
}

function SelectAll({
  checked,
  indeterminate,
  disabled,
  onChange
}: {
  checked: boolean;
  indeterminate: boolean;
  disabled: boolean;
  onChange: (value: boolean) => void;
}) {
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (ref.current) ref.current.indeterminate = indeterminate;
  }, [indeterminate]);
  return (
    <input
      ref={ref}
      type="checkbox"
      className="admin-check"
      checked={checked}
      disabled={disabled}
      onChange={(event) => onChange(event.target.checked)}
      aria-label="全选待审批主机"
    />
  );
}

export function ApprovalsPage() {
  const { refreshPending } = useAuth();
  const toast = useToast();
  const [hosts, setHosts] = useState<AdminHost[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [busyId, setBusyId] = useState<string | null>(null);
  const [bulkLoading, setBulkLoading] = useState(false);
  const [rejectTarget, setRejectTarget] = useState<AdminHost | null>(null);
  const [rejecting, setRejecting] = useState(false);

  const load = useCallback(async (showLoading = true) => {
    if (showLoading) setLoading(true);
    try {
      const data = await api.admin.hosts("pending");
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
    setSelected((prev) => {
      const next = new Set([...prev].filter((id) => hosts.some((host) => host.id === id)));
      return next.size === prev.size ? prev : next;
    });
  }, [hosts]);

  const allSelected = hosts.length > 0 && selected.size === hosts.length;
  const someSelected = selected.size > 0 && !allSelected;

  function toggleOne(id: string, checked: boolean) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (checked) next.add(id);
      else next.delete(id);
      return next;
    });
  }

  async function approveOne(host: AdminHost) {
    if (busyId || bulkLoading) return;
    setBusyId(`${host.id}:approve`);
    try {
      await api.admin.approveHost(host.id);
      toast.push(`已通过「${host.display_name}」的审批`, "ok");
      await load(false);
      await refreshPending();
    } catch (err) {
      toast.push(errorMessage(err), "error");
    } finally {
      setBusyId(null);
    }
  }

  async function approveSelected() {
    if (bulkLoading || selected.size === 0) return;
    const ids = [...selected];
    setBulkLoading(true);
    try {
      const results = await Promise.allSettled(ids.map((id) => api.admin.approveHost(id)));
      const ok = results.filter((item) => item.status === "fulfilled").length;
      const failed = results.length - ok;
      if (ok > 0) toast.push(`已通过 ${ok} 台主机`, "ok");
      if (failed > 0) toast.push(`${failed} 台主机审批失败，请重试`, "error");
      setSelected(new Set());
      await load(false);
      await refreshPending();
    } finally {
      setBulkLoading(false);
    }
  }

  async function confirmReject() {
    if (!rejectTarget || rejecting) return;
    setRejecting(true);
    try {
      await api.admin.disableHost(rejectTarget.id);
      toast.push(`已拒绝并禁用「${rejectTarget.display_name}」`, "ok");
      setRejectTarget(null);
      await load(false);
      await refreshPending();
    } catch (err) {
      toast.push(errorMessage(err), "error");
    } finally {
      setRejecting(false);
    }
  }

  return (
    <>
      <PageHeader
        title="注册审批"
        subtitle="新注册主机需通过审批后才会纳入监控"
        actions={
          <button type="button" className="btn btn--sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw size={13} strokeWidth={1.6} />
            {loading ? "刷新中…" : "刷新"}
          </button>
        }
      />

      <div className="admin-page">
        <div className="admin-toolbar admin-toolbar--approvals">
          <div className="row approval-select">
            <label className="row approval-select__label">
              <SelectAll
                checked={allSelected}
                indeterminate={someSelected}
                disabled={loading || hosts.length === 0 || bulkLoading}
                onChange={(checked) => {
                  setSelected(checked ? new Set(hosts.map((host) => host.id)) : new Set());
                }}
              />
              <span>全选</span>
            </label>
            <span className="approval-selected">
              已选 <span className="mono">{selected.size}</span> 项
            </span>
            <button
              type="button"
              className="btn btn--primary btn--sm"
              onClick={() => void approveSelected()}
              disabled={selected.size === 0 || bulkLoading}
            >
              <Check size={13} strokeWidth={1.8} />
              {bulkLoading ? "正在通过…" : "批量通过"}
            </button>
          </div>
          <span className="dim admin-approvals-count">
            {hosts.length > 0 ? `${hosts.length} 台主机等待审批` : "当前没有待审批主机"}
          </span>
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
            <LoadingBlock label="正在加载待审批主机…" />
          ) : (
            <div className="table-scroll">
              <table className="table admin-table admin-table--approvals">
                <thead>
                  <tr>
                    <th style={{ width: 40 }}>
                      <SelectAll
                        checked={allSelected}
                        indeterminate={someSelected}
                        disabled={hosts.length === 0 || bulkLoading}
                        onChange={(checked) => {
                          setSelected(checked ? new Set(hosts.map((host) => host.id)) : new Set());
                        }}
                      />
                    </th>
                    <th style={{ minWidth: 176 }}>主机</th>
                    <th style={{ width: 92 }}>分组</th>
                    <th style={{ width: 82 }}>负责人</th>
                    <th style={{ width: 116 }}>IP</th>
                    <th style={{ minWidth: 280 }}>CPU / GPU 型号与数量</th>
                    <th style={{ width: 112 }}>登记时间</th>
                    <th style={{ width: 136, textAlign: "right" }}>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {hosts.length === 0 ? (
                    <tr className="admin-empty-row">
                      <td colSpan={8}>
                        <EmptyState
                          icon={<ClipboardCheck size={20} strokeWidth={1.4} />}
                          title="暂无待审批主机"
                          hint="新主机安装 Agent 并完成注册后，会出现在这里。"
                        />
                        <div className="admin-empty-action">
                          <button type="button" className="btn btn--sm" onClick={() => void load()}>
                            刷新列表
                          </button>
                        </div>
                      </td>
                    </tr>
                  ) : (
                    hosts.map((host) => {
                      const rowBusy = busyId?.startsWith(`${host.id}:`) ?? false;
                      return (
                        <tr key={host.id} className={selected.has(host.id) ? "is-selected" : ""}>
                          <td>
                            <input
                              type="checkbox"
                              className="admin-check"
                              checked={selected.has(host.id)}
                              disabled={bulkLoading || rowBusy}
                              onChange={(event) => toggleOne(host.id, event.target.checked)}
                              aria-label={`选择 ${host.display_name}`}
                            />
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
                          <td>{host.group ? <Tag tone="group">{host.group}</Tag> : <span className="dim">{EMPTY}</span>}</td>
                          <td className="muted">{host.owner || EMPTY}</td>
                          <td className="mono admin-ip">{host.ip || EMPTY}</td>
                          <td>
                            <div className="hw-cell">
                              <div className="hw-line">
                                <span className="hw-key">CPU</span>
                                <span className="truncate" title={host.cpu.model}>
                                  {host.cpu.model || "未知型号"}
                                </span>
                                <span className="dim admin-nowrap">
                                  {host.cpu.cores}C/{host.cpu.threads}T
                                </span>
                              </div>
                              <div className="hw-line">
                                <span className="hw-key">GPU</span>
                                <span className="truncate" title={gpuSummary(host)}>
                                  {gpuSummary(host)}
                                </span>
                                {host.gpus.length > 0 ? (
                                  <span className="dim admin-nowrap">共 {host.gpus.length} 卡</span>
                                ) : null}
                              </div>
                            </div>
                          </td>
                          <td className="muted admin-nowrap">{formatDateTime(host.created_at)}</td>
                          <td>
                            <div className="row-actions">
                              <button
                                type="button"
                                className="btn btn--sm"
                                onClick={() => void approveOne(host)}
                                disabled={rowBusy || bulkLoading}
                              >
                                <Check size={13} strokeWidth={1.8} />
                                通过
                              </button>
                              <button
                                type="button"
                                className="btn btn--sm btn--danger"
                                onClick={() => setRejectTarget(host)}
                                disabled={rowBusy || bulkLoading}
                              >
                                <ShieldX size={13} strokeWidth={1.6} />
                                拒绝
                              </button>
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

      {rejectTarget ? (
        <ConfirmDialog
          title="拒绝注册"
          danger
          confirmLabel="拒绝并禁用"
          loading={rejecting}
          onConfirm={() => void confirmReject()}
          onCancel={() => {
            if (!rejecting) setRejectTarget(null);
          }}
        >
          <p>
            将拒绝主机 <strong className="mono">{rejectTarget.display_name}</strong>（
            {rejectTarget.hostname}）的注册申请，并将其状态设为「已禁用」。
          </p>
          <p className="confirm-warning">该主机不会纳入监控；如需重新接入，可在主机管理中启用或重置令牌。</p>
        </ConfirmDialog>
      ) : null}
    </>
  );
}
