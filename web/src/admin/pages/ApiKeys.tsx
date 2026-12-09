import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, KeyRound, Plus, RefreshCw } from "lucide-react";
import { api } from "../../shared/api";
import { EmptyState, Field, Panel } from "../../shared/components";
import { formatDateTime, timeAgo } from "../../shared/format";
import type { ApiKey } from "../../shared/types";
import { errorMessage, useToast } from "../lib/context";
import { ConfirmDialog, CopyButton, ErrorText, LoadingBlock, Modal, PageHeader } from "../components/ui";

export function ApiKeysPage() {
  const toast = useToast();
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [now, setNow] = useState(() => Date.now() / 1000);
  const [createOpen, setCreateOpen] = useState(false);
  const [name, setName] = useState("");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState("");
  const [created, setCreated] = useState<{ name: string; key: string } | null>(null);
  const [revokeTarget, setRevokeTarget] = useState<ApiKey | null>(null);
  const [revoking, setRevoking] = useState(false);

  const load = useCallback(async (showLoading = true) => {
    if (showLoading) setLoading(true);
    try {
      const data = await api.admin.keys();
      setKeys(data.keys);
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

  function openCreate() {
    setName("");
    setCreateError("");
    setCreateOpen(true);
  }

  async function submitCreate(event: FormEvent) {
    event.preventDefault();
    if (creating) return;
    const trimmed = name.trim();
    if (!trimmed) {
      setCreateError("请填写密钥名称");
      return;
    }
    setCreating(true);
    setCreateError("");
    try {
      const result = await api.admin.createKey(trimmed);
      setCreated({ name: result.name, key: result.key });
      setCreateOpen(false);
      setName("");
      toast.push("API 密钥已创建", "ok");
      await load(false);
    } catch (err) {
      setCreateError(errorMessage(err));
    } finally {
      setCreating(false);
    }
  }

  async function confirmRevoke() {
    if (!revokeTarget || revoking) return;
    setRevoking(true);
    try {
      await api.admin.deleteKey(revokeTarget.id);
      toast.push(`已吊销密钥「${revokeTarget.name}」`, "ok");
      setRevokeTarget(null);
      await load(false);
    } catch (err) {
      toast.push(errorMessage(err), "error");
    } finally {
      setRevoking(false);
    }
  }

  const origin = typeof window === "undefined" ? "http://127.0.0.1:8848" : window.location.origin;
  const exampleKey = "hwm_xxxxxxxxxxxxxxxxxxxxxxxx";
  const curl = `curl -H "X-Api-Key: ${exampleKey}" \\\n  ${origin}/api/v1/fleet/idle`;

  return (
    <>
      <PageHeader
        title="API 密钥"
        subtitle="面向 AI Agent 与自动化脚本的只读访问凭据"
        actions={
          <div className="row">
            <button type="button" className="btn btn--sm" onClick={() => void load()} disabled={loading}>
              <RefreshCw size={13} strokeWidth={1.6} />
              {loading ? "刷新中…" : "刷新"}
            </button>
            <button type="button" className="btn btn--primary btn--sm" onClick={openCreate}>
              <Plus size={13} strokeWidth={1.8} />
              新建密钥
            </button>
          </div>
        }
      />

      <div className="admin-page admin-stack">
        <Panel title="Agent 只读 API" icon={<KeyRound size={14} strokeWidth={1.6} />} subtitle="X-Api-Key">
          <p className="api-intro">
            持有密钥的脚本可读取主机列表、单机状态与空闲 GPU 信息，<strong>不能修改任何配置</strong>。
            密钥在请求头 <code className="mono">X-Api-Key</code> 中传递；吊销后立即失效。
          </p>
          <div className="code-block">
            <CopyButton text={curl} label="复制命令" className="code-copy" />
            <pre className="mono">{curl}</pre>
          </div>
          <div className="api-foot">
            <span className="dim">能力清单：</span>
            <a href="/api/v1/meta" target="_blank" rel="noreferrer" className="text-link">
              /api/v1/meta
            </a>
            <span className="dim">·</span>
            <a href="/api-docs" target="_blank" rel="noreferrer" className="text-link">
              完整 API 文档
            </a>
            <span className="dim">· 需携带有效密钥，直接在浏览器打开会返回 401。</span>
          </div>
        </Panel>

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
            <span className="admin-panel-strip__title">已签发密钥</span>
            <span className="dim">{keys.length} 个</span>
          </div>
          {loading && keys.length === 0 ? (
            <LoadingBlock label="正在加载 API 密钥…" />
          ) : (
            <div className="table-scroll">
              <table className="table admin-table admin-table--keys">
                <thead>
                  <tr>
                    <th style={{ minWidth: 180 }}>名称</th>
                    <th style={{ width: 160 }}>前缀</th>
                    <th style={{ width: 128 }}>创建时间</th>
                    <th style={{ width: 118 }}>最后使用</th>
                    <th style={{ width: 88 }}>状态</th>
                    <th style={{ width: 92, textAlign: "right" }}>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {keys.length === 0 ? (
                    <tr className="admin-empty-row">
                      <td colSpan={6}>
                        <EmptyState
                          icon={<KeyRound size={20} strokeWidth={1.4} />}
                          title="暂无 API 密钥"
                          hint="创建密钥后，AI Agent 与脚本即可读取主机状态。"
                        />
                        <div className="admin-empty-action">
                          <button type="button" className="btn btn--sm" onClick={openCreate}>
                            新建密钥
                          </button>
                        </div>
                      </td>
                    </tr>
                  ) : (
                    keys.map((key) => (
                      <tr key={key.id}>
                        <td>
                          <div className="host-cell">
                            <span className="host-cell__name truncate" title={key.name}>
                              {key.name}
                            </span>
                            <span className="host-cell__host">只读凭据</span>
                          </div>
                        </td>
                        <td className="mono admin-key-prefix">{key.prefix}…</td>
                        <td className="muted admin-nowrap">{formatDateTime(key.created_at)}</td>
                        <td className="muted admin-nowrap">
                          {key.last_used_at ? timeAgo(key.last_used_at, now) : "从未使用"}
                        </td>
                        <td>
                          <span className="state">
                            <i className={`dot ${key.enabled ? "dot--online" : "dot--offline"}`} />
                            {key.enabled ? "有效" : "已吊销"}
                          </span>
                        </td>
                        <td>
                          <div className="row-actions">
                            <button
                              type="button"
                              className="btn btn--sm btn--danger"
                              onClick={() => setRevokeTarget(key)}
                              disabled={!key.enabled}
                            >
                              吊销
                            </button>
                          </div>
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

      {createOpen ? (
        <Modal
          title="新建 API 密钥"
          width={520}
          onClose={() => {
            if (!creating) setCreateOpen(false);
          }}
          footer={
            <>
              <button type="button" className="btn" onClick={() => setCreateOpen(false)} disabled={creating}>
                取消
              </button>
              <button type="submit" form="create-key-form" className="btn btn--primary" disabled={creating}>
                {creating ? "创建中…" : "创建密钥"}
              </button>
            </>
          }
        >
          <p className="panel-desc">
            为密钥填写一个便于识别的名称，例如「调度器」「巡检脚本」。创建后完整密钥只显示一次。
          </p>
          <form id="create-key-form" className="form-stack" onSubmit={submitCreate}>
            <Field label="名称" hint="最多 40 个字符。">
              <input
                className="input"
                value={name}
                maxLength={40}
                autoFocus
                placeholder="例如：空闲 GPU 调度器"
                onChange={(event) => {
                  setName(event.target.value);
                  if (createError) setCreateError("");
                }}
                disabled={creating}
              />
            </Field>
            <ErrorText>{createError}</ErrorText>
          </form>
        </Modal>
      ) : null}

      {created ? (
        <Modal
          title="API 密钥已创建"
          subtitle={created.name}
          width={520}
          onClose={() => setCreated(null)}
          footer={
            <>
              <CopyButton text={created.key} label="复制密钥" />
              <button type="button" className="btn btn--primary" onClick={() => setCreated(null)}>
                我已保存
              </button>
            </>
          }
        >
          <div className="banner banner--warn admin-inline-banner">
            <AlertTriangle size={14} strokeWidth={1.6} />
            <span>完整密钥仅显示一次，关闭后无法再次查看。请立即复制并妥善保存。</span>
          </div>
          <div className="token-box mono">{created.key}</div>
          <p className="panel-desc">
            使用方式：在请求头中携带 <code className="mono">X-Api-Key</code>，例如上方示例命令。
          </p>
        </Modal>
      ) : null}

      {revokeTarget ? (
        <ConfirmDialog
          title="吊销 API 密钥"
          danger
          confirmLabel="吊销密钥"
          loading={revoking}
          onConfirm={() => void confirmRevoke()}
          onCancel={() => {
            if (!revoking) setRevokeTarget(null);
          }}
        >
          <p>
            即将吊销密钥 <strong>{revokeTarget.name}</strong>
            <span className="mono admin-key-prefix">（{revokeTarget.prefix}…）</span>。
          </p>
          <p className="confirm-warning">使用该密钥的 Agent 或脚本会立即收到 401，且无法恢复，只能重新创建。</p>
        </ConfirmDialog>
      ) : null}
    </>
  );
}
