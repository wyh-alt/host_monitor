import { useEffect, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Copy, X } from "lucide-react";
import { useToast } from "../lib/context";

/* ------------------------------------------------------------------ 页头 */

export function PageHeader({
  title,
  subtitle,
  actions
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <header className="admin-pagehead">
      <div className="admin-pagehead__inner">
        <div className="admin-pagehead__text">
          <h1>{title}</h1>
          {subtitle ? <p>{subtitle}</p> : null}
        </div>
        {actions ? <div className="admin-pagehead__actions">{actions}</div> : null}
      </div>
    </header>
  );
}

/* ------------------------------------------------------------------ 图标按钮 */

export function IconButton({
  label,
  onClick,
  disabled = false,
  danger = false,
  children
}: {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  danger?: boolean;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      className={`icon-btn ${danger ? "icon-btn--danger" : ""}`}
      title={label}
      aria-label={label}
      onClick={onClick}
      disabled={disabled}
    >
      {children}
    </button>
  );
}

/* ------------------------------------------------------------------ 弹窗 */

export function Modal({
  title,
  subtitle,
  onClose,
  children,
  footer,
  width = 520
}: {
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
  width?: number;
}) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = previous;
    };
  }, [onClose]);

  return createPortal(
    <div
      className="modal-overlay"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        className="modal"
        style={{ width }}
        role="dialog"
        aria-modal="true"
        aria-label={title}
      >
        <header className="modal__head">
          <div className="modal__heading">
            <h2 className="modal__title">{title}</h2>
            {subtitle ? <span className="modal__sub">{subtitle}</span> : null}
          </div>
          <button type="button" className="icon-btn" title="关闭" aria-label="关闭" onClick={onClose}>
            <X size={15} strokeWidth={1.6} />
          </button>
        </header>
        <div className="modal__body">{children}</div>
        {footer ? <footer className="modal__foot">{footer}</footer> : null}
      </section>
    </div>,
    document.body
  );
}

export function ConfirmDialog({
  title,
  children,
  confirmLabel = "确认",
  danger = false,
  loading = false,
  onConfirm,
  onCancel
}: {
  title: string;
  children: ReactNode;
  confirmLabel?: string;
  danger?: boolean;
  loading?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <Modal
      title={title}
      width={520}
      onClose={() => {
        if (!loading) onCancel();
      }}
      footer={
        <>
          <button type="button" className="btn" onClick={onCancel} disabled={loading}>
            取消
          </button>
          <button
            type="button"
            className={`btn ${danger ? "btn--danger" : "btn--primary"}`}
            onClick={onConfirm}
            disabled={loading}
          >
            {loading ? "处理中…" : confirmLabel}
          </button>
        </>
      }
    >
      <div className="confirm-copy">{children}</div>
    </Modal>
  );
}

/* ------------------------------------------------------------------ 复制 */

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      const area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(area);
      return ok;
    } catch {
      return false;
    }
  }
}

export function CopyButton({
  text,
  label = "复制",
  iconOnly = false,
  className = ""
}: {
  text: string;
  label?: string;
  iconOnly?: boolean;
  className?: string;
}) {
  const { push } = useToast();
  return (
    <button
      type="button"
      className={`btn btn--sm ${iconOnly ? "btn--icon" : ""} ${className}`}
      title={label}
      aria-label={label}
      onClick={async () => {
        const ok = await copyText(text);
        push(ok ? "已复制到剪贴板" : "复制失败，请手动选择文本", ok ? "ok" : "error");
      }}
    >
      <Copy size={13} strokeWidth={1.6} />
      {iconOnly ? null : label}
    </button>
  );
}

/* ------------------------------------------------------------------ 状态块 */

export function LoadingBlock({ label = "加载中…", minHeight = 160 }: { label?: string; minHeight?: number }) {
  return (
    <div className="admin-loading-block" style={{ minHeight }}>
      {label}
    </div>
  );
}

export function ErrorText({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <div className="form-error" role="alert">
      {children}
    </div>
  );
}
