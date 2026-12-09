import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  ClipboardCheck,
  KeyRound,
  LogOut,
  ScrollText,
  Server,
  Settings2,
  User
} from "lucide-react";
import { BrandMark } from "../../shared/shell";
import { useAuth } from "../lib/context";
import { ChangePasswordDialog } from "../components/PasswordForm";

const NAV = [
  { to: "/hosts", label: "主机管理", icon: Server },
  { to: "/approvals", label: "注册审批", icon: ClipboardCheck },
  { to: "/api-keys", label: "API 密钥", icon: KeyRound },
  { to: "/settings", label: "系统设置", icon: Settings2 },
  { to: "/audit", label: "审计日志", icon: ScrollText }
];

export function AdminShell() {
  const { session, pendingCount, logout } = useAuth();
  const [changingPassword, setChangingPassword] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);

  async function handleLogout() {
    if (loggingOut) return;
    setLoggingOut(true);
    try {
      await logout();
    } finally {
      setLoggingOut(false);
    }
  }

  return (
    <div className="admin-app">
      <aside className="admin-sidebar">
        <div className="admin-sidebar__brand">
          <BrandMark />
          <div className="admin-sidebar__brandtext">
            <span className="admin-brand-name">Host Monitor</span>
            <span className="admin-brand-sub">管理配置</span>
          </div>
        </div>

        <nav className="admin-nav" aria-label="管理端导航">
          {NAV.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                title={item.label}
                className={({ isActive }) => `admin-nav__link ${isActive ? "active" : ""}`}
              >
                <Icon size={16} strokeWidth={1.6} />
                <span className="admin-nav__label">{item.label}</span>
                {item.to === "/approvals" && pendingCount > 0 ? (
                  <span className="admin-nav__badge" title={`${pendingCount} 台待审批`}>
                    {pendingCount > 99 ? "99+" : pendingCount}
                  </span>
                ) : null}
              </NavLink>
            );
          })}
        </nav>

        <div className="admin-sidebar__foot">
          <a className="admin-side-link" href="/" title="返回监控总览">
            <ArrowLeft size={14} strokeWidth={1.6} />
            <span>返回监控总览</span>
          </a>
          <div className="admin-user">
            <User size={14} strokeWidth={1.6} />
            <span className="admin-user__name">{session?.username ?? "admin"}</span>
          </div>
          <button
            type="button"
            className="admin-side-link admin-side-link--button"
            onClick={handleLogout}
            disabled={loggingOut}
            title="注销登录"
          >
            <LogOut size={14} strokeWidth={1.6} />
            <span>{loggingOut ? "正在注销…" : "注销登录"}</span>
          </button>
          <div className="admin-version mono">v{session?.version ?? "1.0.0"}</div>
        </div>
      </aside>

      <div className="admin-main">
        {session?.must_change_password ? (
          <div className="admin-banner-wrap">
            <div className="banner banner--warn admin-password-banner">
              <AlertTriangle size={15} strokeWidth={1.6} />
              <div className="admin-password-banner__text">
                <strong>当前仍在使用初始密码</strong>
                <span>为保障管理端安全，请尽快修改管理员密码。</span>
              </div>
              <button type="button" className="btn btn--sm" onClick={() => setChangingPassword(true)}>
                立即修改
              </button>
            </div>
          </div>
        ) : null}
        <Outlet />
      </div>

      {changingPassword ? <ChangePasswordDialog onClose={() => setChangingPassword(false)} /> : null}
    </div>
  );
}
