import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode
} from "react";
import { api, ApiError } from "../../shared/api";
import type { SessionInfo } from "../../shared/types";

/* ------------------------------------------------------------------ 工具 */

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error && error.message) return error.message;
  return "操作失败，请稍后重试";
}

/* ------------------------------------------------------------------ Toast */

export type ToastTone = "ok" | "error" | "info";

interface ToastItem {
  id: number;
  message: string;
  tone: ToastTone;
}

interface ToastValue {
  push: (message: string, tone?: ToastTone) => void;
}

const ToastContext = createContext<ToastValue | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const nextId = useRef(0);

  const push = useCallback((message: string, tone: ToastTone = "info") => {
    const id = (nextId.current += 1);
    setItems((prev) => [...prev.slice(-3), { id, message, tone }]);
    window.setTimeout(() => {
      setItems((prev) => prev.filter((item) => item.id !== id));
    }, 2800);
  }, []);

  const value = useMemo(() => ({ push }), [push]);

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="toast-wrap" aria-live="polite" aria-atomic="false">
        {items.map((item) => (
          <div
            key={item.id}
            role="status"
            className={`toast ${item.tone === "ok" ? "toast--ok" : item.tone === "error" ? "toast--error" : ""}`}
          >
            {item.message}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastValue {
  const value = useContext(ToastContext);
  if (!value) throw new Error("useToast 必须在 ToastProvider 内使用");
  return value;
}

/* ------------------------------------------------------------------ 会话 */

interface AuthValue {
  session: SessionInfo | null;
  loading: boolean;
  pendingCount: number;
  refreshPending: () => Promise<void>;
  setSession: (session: SessionInfo | null) => void;
  setMustChangePassword: (value: boolean) => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);

const FALLBACK_SESSION: SessionInfo = {
  authenticated: false,
  username: null,
  site_name: "",
  must_change_password: false,
  version: "1.0.0"
};

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [pendingCount, setPendingCount] = useState(0);

  useEffect(() => {
    let alive = true;
    api.admin
      .session()
      .then((data) => {
        if (alive) setSession(data);
      })
      .catch(() => {
        if (alive) setSession(FALLBACK_SESSION);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, []);

  /* 401 全局兜底：任何管理端请求失效都回到登录页 */
  useEffect(() => {
    const onUnauthorized = () => {
      setSession((prev) => (prev && prev.authenticated ? { ...prev, authenticated: false } : prev));
    };
    window.addEventListener("admin:unauthorized", onUnauthorized);
    return () => window.removeEventListener("admin:unauthorized", onUnauthorized);
  }, []);

  const refreshPending = useCallback(async () => {
    if (!session?.authenticated) {
      setPendingCount(0);
      return;
    }
    try {
      const data = await api.admin.hosts("pending");
      setPendingCount(data.hosts.length);
    } catch {
      /* 徽标是辅助信息，失败不打断当前页面；401 由全局事件处理 */
    }
  }, [session?.authenticated]);

  useEffect(() => {
    if (!session?.authenticated) {
      setPendingCount(0);
      return;
    }
    void refreshPending();
    const timer = window.setInterval(() => {
      void refreshPending();
    }, 60_000);
    return () => window.clearInterval(timer);
  }, [session?.authenticated, refreshPending]);

  const setMustChangePassword = useCallback((value: boolean) => {
    setSession((prev) => (prev ? { ...prev, must_change_password: value } : prev));
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.admin.logout();
    } catch {
      /* 本地会话仍然清理 */
    }
    setSession((prev) => (prev ? { ...prev, authenticated: false } : prev));
    setPendingCount(0);
  }, []);

  const value = useMemo(
    () => ({
      session,
      loading,
      pendingCount,
      refreshPending,
      setSession,
      setMustChangePassword,
      logout
    }),
    [session, loading, pendingCount, refreshPending, setMustChangePassword, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth 必须在 AuthProvider 内使用");
  return value;
}
