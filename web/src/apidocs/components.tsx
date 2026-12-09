import { useState, type ReactNode } from "react";
import { Check, Copy } from "lucide-react";

export type FieldRow = {
  name: string;
  type: string;
  req?: "必填" | "可选" | "可空" | "—";
  desc: ReactNode;
};

export type HttpMethod = "GET" | "POST" | "PATCH" | "PUT" | "DELETE" | "WS";

export function DocSection({
  id,
  title,
  lead,
  children
}: {
  id: string;
  title: string;
  lead?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section id={id} className="doc-section" data-doc>
      <div className="doc-section__head">
        <h2>
          {title}
          <a className="doc-anchor" href={`#${id}`} aria-label={`${title} 锚点`}>
            #
          </a>
        </h2>
      </div>
      {lead ? <p className="doc-lead">{lead}</p> : null}
      {children}
    </section>
  );
}

export function Endpoint({
  method,
  path,
  auth,
  summary,
  children
}: {
  method: HttpMethod;
  path: string;
  auth: string;
  summary?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div className="endpoint">
      <div className="endpoint__head">
        <span className={`method method--${method.toLowerCase()}`}>{method}</span>
        <code className="endpoint__path">{path}</code>
        <span className="endpoint__auth">{auth}</span>
      </div>
      {summary ? <p className="endpoint__summary">{summary}</p> : null}
      {children ? <div className="endpoint__body">{children}</div> : null}
    </div>
  );
}

export function FieldTable({ rows, dense = false }: { rows: FieldRow[]; dense?: boolean }) {
  return (
    <div className={`field-table-wrap ${dense ? "field-table-wrap--dense" : ""}`}>
      <table className="field-table">
        <thead>
          <tr>
            <th style={{ width: "27%" }}>字段</th>
            <th style={{ width: "22%" }}>类型</th>
            <th style={{ width: "10%" }}>约束</th>
            <th>说明</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.name}>
              <td>
                <code className="field-name">{row.name}</code>
              </td>
              <td>
                <code className="field-type">{row.type}</code>
              </td>
              <td>
                <span className={`field-req field-req--${row.req === "必填" ? "required" : "optional"}`}>
                  {row.req ?? "—"}
                </span>
              </td>
              <td>{row.desc}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function CodeBlock({
  code,
  lang = "bash",
  title
}: {
  code: string;
  lang?: string;
  title?: string;
}) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    const text = code.trim();
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
      } else {
        throw new Error("clipboard unavailable");
      }
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      // 局域网 HTTP 不是安全上下文，navigator.clipboard 不可用，退回 textarea
      const area = document.createElement("textarea");
      area.value = text;
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      try {
        document.execCommand("copy");
        setCopied(true);
        window.setTimeout(() => setCopied(false), 1600);
      } finally {
        document.body.removeChild(area);
      }
    }
  }

  return (
    <div className="code-block">
      <div className="code-block__head">
        <span>{title ?? lang}</span>
        <button type="button" className="code-block__copy" onClick={copy} aria-label="复制代码">
          {copied ? <Check size={13} strokeWidth={1.8} /> : <Copy size={13} strokeWidth={1.8} />}
          {copied ? "已复制" : "复制"}
        </button>
      </div>
      <pre>
        <code>{code.trim()}</code>
      </pre>
    </div>
  );
}

export function Callout({
  tone = "info",
  title,
  children
}: {
  tone?: "info" | "warn" | "tip";
  title?: string;
  children: ReactNode;
}) {
  return (
    <div className={`callout callout--${tone}`}>
      {title ? <div className="callout__title">{title}</div> : null}
      <div className="callout__body">{children}</div>
    </div>
  );
}

export function Pill({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "blue" | "green" | "amber" }) {
  return <span className={`doc-pill doc-pill--${tone}`}>{children}</span>;
}

export function InlineCode({ children }: { children: ReactNode }) {
  return <code className="inline-code">{children}</code>;
}
