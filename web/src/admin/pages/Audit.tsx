import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, RefreshCw, ScrollText } from "lucide-react";
import { api } from "../../shared/api";
import { EmptyState, Panel } from "../../shared/components";
import { formatDateTime } from "../../shared/format";
import type { AuditLog } from "../../shared/types";
import { errorMessage } from "../lib/context";
import { LoadingBlock, PageHeader } from "../components/ui";

const ACTION_LABELS: Record<string, string> = {
  login: "登录",
  login_failed: "登录失败",
  logout: "注销",
  approve_host: "审批主机",
  disable_host: "禁用主机",
  enable_host: "启用主机",
  update_host: "修改主机",
  delete_host: "删除主机",
  reset_token: "重置令牌",
  update_settings: "修改设置",
  create_api_key: "创建密钥",
  delete_api_key: "吊销密钥",
  change_password: "修改密码",
  register: "主机注册",
  startup: "服务启动",
  shutdown: "服务停止"
};

function actorLabel(actor: string): string {
  if (!actor) return "—";
  if (actor === "admin") return "管理员";
  if (actor === "system") return "系统";
  if (actor === "anonymous") return "匿名";
  if (actor.startsWith("agent:")) return `Agent ${actor.slice(6)}`;
  return actor;
}

function actionLabel(action: string): string {
  return ACTION_LABELS[action] ?? action;
}

export function AuditPage() {
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  const load = useCallback(async (showLoading = true) => {
    if (showLoading) setLoading(true);
    try {
      const data = await api.admin.audit(100);
      setLogs(data.logs);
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

  return (
    <>
      <PageHeader
        title="审计日志"
        subtitle="记录登录、审批、设置与密钥等关键操作"
        actions={
          <button type="button" className="btn btn--sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw size={13} strokeWidth={1.6} />
            {loading ? "刷新中…" : "刷新"}
          </button>
        }
      />

      <div className="admin-page">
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
          <div className="admin-panel-strip">
            <span className="admin-panel-strip__title">最近操作</span>
            <span className="dim">最多展示 100 条</span>
          </div>
          {loading && logs.length === 0 ? (
            <LoadingBlock label="正在加载审计日志…" />
          ) : (
            <div className="table-scroll">
              <table className="table admin-table admin-table--audit">
                <thead>
                  <tr>
                    <th style={{ width: 132 }}>时间</th>
                    <th style={{ width: 122 }}>操作者</th>
                    <th style={{ width: 108 }}>动作</th>
                    <th style={{ width: 190 }}>对象</th>
                    <th>详情</th>
                  </tr>
                </thead>
                <tbody>
                  {logs.length === 0 ? (
                    <tr className="admin-empty-row">
                      <td colSpan={5}>
                        <EmptyState
                          icon={<ScrollText size={20} strokeWidth={1.4} />}
                          title="暂无审计记录"
                          hint="登录、审批、修改设置等操作会记录在这里。"
                        />
                      </td>
                    </tr>
                  ) : (
                    logs.map((log) => (
                      <tr key={log.id}>
                        <td className="mono admin-nowrap admin-audit-time">{formatDateTime(log.ts)}</td>
                        <td className="muted admin-nowrap">{actorLabel(log.actor)}</td>
                        <td className="admin-nowrap">
                          <span className={`audit-action ${ACTION_LABELS[log.action] ? "" : "mono"}`}>
                            {actionLabel(log.action)}
                          </span>
                        </td>
                        <td>
                          <span className="mono admin-audit-target truncate" title={log.target || "—"}>
                            {log.target || "—"}
                          </span>
                        </td>
                        <td>
                          <span className="audit-detail truncate" title={log.detail || "—"}>
                            {log.detail || "—"}
                          </span>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      </div>
    </>
  );
}
