import { useState, type FormEvent } from "react";
import { ArrowLeft, LockKeyhole } from "lucide-react";
import { api } from "../../shared/api";
import { BrandMark } from "../../shared/shell";
import { errorMessage, useAuth } from "../lib/context";

export function LoginPage() {
  const { session, setSession } = useAuth();
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (loading) return;
    if (!password) {
      setError("请输入管理员密码");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const result = await api.admin.login(password);
      try {
        const next = await api.admin.session();
        setSession(next);
      } catch {
        setSession({
          authenticated: true,
          username: "admin",
          site_name: session?.site_name ?? "",
          must_change_password: Boolean(result.must_change_password),
          version: session?.version ?? "1.0.0"
        });
      }
    } catch (err) {
      setError(errorMessage(err));
      setPassword("");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="login-screen">
      <section className="login-card">
        <div className="login-brand">
          <BrandMark />
          <div className="login-brand__text">
            <span className="login-brand__name">Host Monitor</span>
            <span className="login-brand__sub">{session?.site_name || "主机与算力监控"}</span>
          </div>
        </div>

        <h1 className="login-title">管理配置</h1>
        <p className="login-sub">Host Monitor 控制台</p>

        <form className="login-form" onSubmit={submit}>
          <label className="field">
            <span>管理员密码</span>
            <div className="login-input-wrap">
              <LockKeyhole size={14} strokeWidth={1.6} />
              <input
                className="input"
                type="password"
                value={password}
                autoFocus
                autoComplete="current-password"
                placeholder="请输入管理员密码"
                onChange={(event) => {
                  setPassword(event.target.value);
                  if (error) setError("");
                }}
                disabled={loading}
              />
            </div>
          </label>
          <div className="login-error" role="alert">
            {error}
          </div>
          <button className="btn btn--primary login-btn" type="submit" disabled={loading}>
            {loading ? "正在登录…" : "登录"}
          </button>
        </form>

        <div className="login-footer">
          <span className="mono">v{session?.version ?? "1.0.0"}</span>
          <a className="login-back" href="/">
            <ArrowLeft size={12} strokeWidth={1.6} />
            返回监控总览
          </a>
        </div>
      </section>
    </main>
  );
}
