import { Link } from "react-router-dom";
import type { ReactNode } from "react";
import { formatClock } from "./format";
import { useNow } from "./hooks";

export function BrandMark() {
  return (
    <span className="brand-mark" aria-hidden="true">
      <i />
      <i />
      <i />
    </span>
  );
}

export function TopBar({ connected }: { connected: boolean }) {
  const now = useNow();
  return (
    <header className="topbar">
      <div className="topbar__inner">
        <Link to="/" className="brand" aria-label="返回监控总览">
          <BrandMark />
          <span className="brand__text">
            <span className="brand__name">Host Monitor</span>
            <span className="brand__sub">主机与算力监控</span>
          </span>
        </Link>

        <div className="topbar__right">
          <span className={`live-chip ${connected ? "live-chip--on" : "live-chip--off"}`}>
            <i className="dot" />
            {connected ? "实时数据" : "正在重连"}
          </span>
          <span className="clock">{formatClock(now)}</span>
        </div>
      </div>
    </header>
  );
}

export function Page({ children }: { children: ReactNode }) {
  return <main className="page">{children}</main>;
}
