import type { CSSProperties, ReactNode } from "react";
import type { HostState, HostStatus } from "./types";
import { hostStateInfo } from "./format";

/* ------------------------------------------------------------------ 面板 */

export function Panel({
  title,
  icon,
  subtitle,
  actions,
  children,
  flush = false,
  className = "",
  bodyClassName = "",
  style
}: {
  title?: ReactNode;
  icon?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  flush?: boolean;
  className?: string;
  bodyClassName?: string;
  style?: CSSProperties;
}) {
  return (
    <section className={`panel ${className}`} style={style}>
      {(title || actions) && (
        <header className="panel__head">
          <div className="panel__title">
            {icon}
            <span>{title}</span>
            {subtitle && <span className="panel__sub">{subtitle}</span>}
          </div>
          {actions && <div className="panel__actions">{actions}</div>}
        </header>
      )}
      <div className={`panel__body ${flush ? "panel__body--flush" : ""} ${bodyClassName}`}>{children}</div>
    </section>
  );
}

/* ------------------------------------------------------------------ 状态 */

export function StateBadge({
  state,
  status,
  busy,
  idle
}: {
  state: HostState;
  status: HostStatus;
  busy: boolean;
  idle: boolean;
}) {
  const info = hostStateInfo({ state, status, busy, idle });
  return (
    <span className={`state state--${info.tone}`}>
      <i className={`dot dot--${info.tone === "disabled" ? "offline" : info.tone}`} />
      {info.label}
    </span>
  );
}

export function Dot({ tone, pulse = false }: { tone: string; pulse?: boolean }) {
  return <i className={`dot dot--${tone} ${pulse ? "dot--pulse" : ""}`} />;
}

/* ------------------------------------------------------------------ 指标 */

export function Meter({
  value,
  tone,
  height = 4
}: {
  value: number | null | undefined;
  tone?: "" | "ok" | "warn" | "crit";
  height?: number;
}) {
  const width = Math.max(0, Math.min(100, value ?? 0));
  return (
    <div className={`meter ${tone ? `meter--${tone}` : ""}`} style={{ height }}>
      <i style={{ width: `${width}%` }} />
    </div>
  );
}

export function Sparkline({
  values,
  width = 64,
  height = 18,
  stroke = "var(--accent)"
}: {
  values: number[];
  width?: number;
  height?: number;
  stroke?: string;
}) {
  if (!values || values.length < 2) {
    return <span className="spark spark--empty" style={{ width, height }} />;
  }
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const span = Math.max(1, max - min);
  const step = width / (values.length - 1);
  const points = values
    .map((value, index) => {
      const x = index * step;
      const y = height - 1 - ((value - min) / span) * (height - 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <svg className="spark" width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
      <polyline
        points={points}
        fill="none"
        stroke={stroke}
        strokeWidth="1.2"
        strokeLinejoin="round"
        strokeLinecap="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}

/* ------------------------------------------------------------------ 分段控件 */

export function Segmented<T extends string>({
  value,
  options,
  onChange
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
}) {
  return (
    <div className="segmented" role="tablist">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          role="tab"
          aria-selected={option.value === value}
          className={option.value === value ? "active" : ""}
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ 空态 */

export function EmptyState({
  icon,
  title,
  hint
}: {
  icon?: ReactNode;
  title: string;
  hint?: string;
}) {
  return (
    <div className="empty">
      {icon}
      <div>{title}</div>
      {hint && <div className="dim" style={{ fontSize: 11 }}>{hint}</div>}
    </div>
  );
}

/* ------------------------------------------------------------------ 其他 */

export function Tag({ children, tone }: { children: ReactNode; tone?: "group" }) {
  return <span className={`tag ${tone === "group" ? "tag--group" : ""}`}>{children}</span>;
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
      {hint && <span className="hint">{hint}</span>}
    </label>
  );
}
