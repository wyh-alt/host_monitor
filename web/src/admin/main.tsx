import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import "@fontsource/public-sans/400.css";
import "@fontsource/public-sans/500.css";
import "@fontsource/public-sans/600.css";
import "@fontsource/public-sans/700.css";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/500.css";
import "../shared/styles/tokens.css";
import "../shared/styles/base.css";
import "./admin.css";
import App from "./App";
import { AuthProvider, ToastProvider } from "./lib/context";

/**
 * 全局兜底：任何管理端接口返回 401 时，通知外壳切回登录页。
 * shared/api.ts 保持不变，这里只在管理端入口做一次 fetch 观察。
 */
const nativeFetch = window.fetch.bind(window);
window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
  const response = await nativeFetch(input, init);
  if (response.status === 401) {
    const url =
      typeof input === "string"
        ? input
        : input instanceof URL
          ? input.toString()
          : input instanceof Request
            ? input.url
            : String(input);
    if (url.includes("/api/admin/") && !url.includes("/api/admin/login")) {
      window.dispatchEvent(new Event("admin:unauthorized"));
    }
  }
  return response;
};

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <BrowserRouter basename="/admin">
      <ToastProvider>
        <AuthProvider>
          <App />
        </AuthProvider>
      </ToastProvider>
    </BrowserRouter>
  </React.StrictMode>
);
