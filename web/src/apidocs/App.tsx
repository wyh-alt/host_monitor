import { useEffect, useMemo, useState } from "react";
import { ArrowLeft, Search } from "lucide-react";
import { GettingStartedSections } from "./sections/GettingStarted";
import { AgentSections } from "./sections/Agent";
import { MonitoringSections } from "./sections/Monitoring";
import { AgentApiSections } from "./sections/AgentApi";
import { AdminSections } from "./sections/Admin";
import { ModelSections } from "./sections/Models";
import { ExampleSections } from "./sections/Examples";
import { Pill } from "./components";

type NavItem = { id: string; label: string };

const NAV: { title: string; items: NavItem[] }[] = [
  {
    title: "开始使用",
    items: [
      { id: "overview", label: "概览" },
      { id: "conventions", label: "通用约定" },
      { id: "auth", label: "认证与权限" },
      { id: "errors", label: "错误与状态码" }
    ]
  },
  {
    title: "被控端接口",
    items: [
      { id: "agent-register", label: "注册" },
      { id: "agent-report", label: "上报" },
      { id: "agent-autorun", label: "autorun 显存同步" },
      { id: "agent-config", label: "配置与注销" }
    ]
  },
  {
    title: "监控只读接口",
    items: [
      { id: "api-overview", label: "总览" },
      { id: "api-hosts", label: "主机列表" },
      { id: "api-host-detail", label: "单机详情" },
      { id: "api-series", label: "单机时序" },
      { id: "api-fleet-series", label: "整队时序" },
      { id: "api-processes", label: "进程与内存构成" },
      { id: "api-events", label: "事件" },
      { id: "api-websocket", label: "WebSocket" }
    ]
  },
  {
    title: "Agent API /api/v1",
    items: [
      { id: "v1-meta", label: "能力清单" },
      { id: "v1-overview", label: "集群概览" },
      { id: "v1-hosts", label: "主机列表" },
      { id: "v1-idle", label: "空闲 GPU 查询" },
      { id: "v1-host-detail", label: "单机详情与时序" }
    ]
  },
  {
    title: "管理端接口",
    items: [
      { id: "admin-auth", label: "登录与会话" },
      { id: "admin-hosts", label: "主机台账" },
      { id: "admin-settings", label: "系统设置" },
      { id: "admin-keys", label: "API 密钥与审计" }
    ]
  },
  {
    title: "数据模型",
    items: [
      { id: "model-host", label: "HostSummary" },
      { id: "model-gpu-disk", label: "GPU 与磁盘" },
      { id: "model-process-event", label: "进程、事件与时序点" },
      { id: "model-settings", label: "设置、密钥与错误" }
    ]
  },
  {
    title: "接入示例",
    items: [
      { id: "example-curl", label: "curl" },
      { id: "example-python", label: "Python" },
      { id: "example-cli", label: "命令行" },
      { id: "example-mcp", label: "MCP" },
      { id: "versioning", label: "版本与兼容" }
    ]
  }
];

function BrandMark() {
  return (
    <span className="docs-brand__mark" aria-hidden="true">
      <i />
      <i />
      <i />
    </span>
  );
}

export default function ApiDocs() {
  const [active, setActive] = useState("overview");
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (window.location.hash) {
      const id = decodeURIComponent(window.location.hash.slice(1));
      window.requestAnimationFrame(() => {
        document.getElementById(id)?.scrollIntoView({ block: "start" });
      });
    }
  }, []);

  useEffect(() => {
    const sections = Array.from(document.querySelectorAll<HTMLElement>("section[data-doc]"));
    if (sections.length === 0) return;

    const onScroll = () => {
      let current = sections[0].id;
      for (const section of sections) {
        if (section.getBoundingClientRect().top <= 96) current = section.id;
      }
      setActive(current);
    };

    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const filteredNav = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return NAV;
    return NAV.map((group) => ({
      ...group,
      items: group.items.filter(
        (item) => item.label.toLowerCase().includes(needle) || item.id.toLowerCase().includes(needle)
      )
    })).filter((group) => group.items.length > 0);
  }, [query]);

  return (
    <>
      <header className="docs-topbar">
        <div className="docs-topbar__inner">
          <a className="docs-brand" href="/" aria-label="返回监控总览">
            <BrandMark />
            <span className="docs-brand__name">Host Monitor</span>
            <span className="docs-brand__divider" />
            <span className="docs-brand__page">API 文档</span>
          </a>
          <div className="docs-topbar__right">
            <span className="docs-version">v1.0.0</span>
            <a className="docs-back" href="/">
              <ArrowLeft size={13} strokeWidth={1.7} />
              返回监控总览
            </a>
          </div>
        </div>
      </header>

      <div className="docs-shell">
        <aside className="docs-sidebar">
          <div className="docs-search">
            <Search size={14} strokeWidth={1.7} />
            <input
              type="search"
              placeholder="筛选章节"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              aria-label="筛选章节"
            />
          </div>
          <nav className="docs-nav" aria-label="文档导航">
            {filteredNav.length === 0 ? (
              <div className="docs-nav__empty">没有匹配的章节</div>
            ) : (
              filteredNav.map((group) => (
                <div className="docs-nav__group" key={group.title}>
                  <div className="docs-nav__title">{group.title}</div>
                  <div className="docs-nav__list">
                    {group.items.map((item) => (
                      <a
                        key={item.id}
                        href={`#${item.id}`}
                        className={`docs-nav__link ${active === item.id ? "active" : ""}`}
                      >
                        {item.label}
                      </a>
                    ))}
                  </div>
                </div>
              ))
            )}
          </nav>
        </aside>

        <main className="docs-main">
          <div className="docs-hero">
            <div className="docs-hero__eyebrow">Host Monitor · 开发者文档</div>
            <h1>API 接口文档</h1>
            <p>
              面向被控端开发、内部系统集成与 AI Agent 调度。本文档覆盖全部公开接口、请求与响应字段类型、
              认证方式、错误码、数据模型与调用示例。所有接口默认在同一端口 8848 上提供。
            </p>
            <div className="docs-hero__meta">
              <Pill tone="blue">REST v1</Pill>
              <Pill>JSON / UTF-8</Pill>
              <Pill>WebSocket</Pill>
              <Pill>MCP</Pill>
              <Pill tone="green">局域网</Pill>
            </div>
          </div>

          <GettingStartedSections />
          <AgentSections />
          <MonitoringSections />
          <AgentApiSections />
          <AdminSections />
          <ModelSections />
          <ExampleSections />

          <footer className="docs-footer">
            <span>Host Monitor 1.0.0 · 最后更新 2026-12-09</span>
            <span>
              <a href="/api/docs">OpenAPI</a>
              {" · "}
              <a href="/">监控总览</a>
            </span>
          </footer>
        </main>
      </div>
    </>
  );
}
