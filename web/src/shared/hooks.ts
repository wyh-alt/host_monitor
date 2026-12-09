import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import type { Overview } from "./types";

/** 每秒刷新的当前时间，用于相对时间展示。 */
export function useNow(intervalMs = 1000): number {
  const [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now() / 1000), intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs]);
  return now;
}

export interface LiveOverview {
  data: Overview | null;
  connected: boolean;
  error: string | null;
  lastMessageAt: number | null;
  refresh: () => void;
}

/** WebSocket 实时总览，断线指数退避重连，断开期间回退到轮询。 */
export function useLiveOverview(onSnapshot?: (data: Overview) => void): LiveOverview {
  const [data, setData] = useState<Overview | null>(null);
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastMessageAt, setLastMessageAt] = useState<number | null>(null);
  const callbackRef = useRef(onSnapshot);
  callbackRef.current = onSnapshot;

  const load = () => {
    api
      .overview()
      .then((next) => {
        setData(next);
        setError(null);
        callbackRef.current?.(next);
      })
      .catch((err: Error) => setError(err.message));
  };

  useEffect(() => {
    let alive = true;
    let socket: WebSocket | null = null;
    let retryTimer = 0;
    let retryDelay = 1000;

    load();

    const connect = () => {
      if (!alive) return;
      const protocol = window.location.protocol === "https:" ? "wss" : "ws";
      try {
        socket = new WebSocket(`${protocol}://${window.location.host}/ws/live`);
      } catch {
        retryTimer = window.setTimeout(connect, retryDelay);
        return;
      }
      socket.onopen = () => {
        if (!alive) return;
        setConnected(true);
        setError(null);
        retryDelay = 1000;
      };
      socket.onmessage = (event) => {
        try {
          const message = JSON.parse(event.data);
          if (message?.type === "snapshot") {
            setData(message as Overview);
            setLastMessageAt(Date.now() / 1000);
            callbackRef.current?.(message as Overview);
          }
        } catch {
          /* 忽略非法消息 */
        }
      };
      socket.onclose = () => {
        if (!alive) return;
        setConnected(false);
        retryTimer = window.setTimeout(connect, retryDelay);
        retryDelay = Math.min(retryDelay * 1.6, 10000);
      };
      socket.onerror = () => socket?.close();
    };

    connect();

    const poll = window.setInterval(() => {
      if (!socket || socket.readyState !== WebSocket.OPEN) load();
    }, 12000);

    return () => {
      alive = false;
      window.clearInterval(poll);
      window.clearTimeout(retryTimer);
      socket?.close();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return { data, connected, error, lastMessageAt, refresh: load };
}

/** 简单的轮询 Hook。 */
export function usePolling<T>(
  fetcher: () => Promise<T>,
  intervalMs: number,
  deps: unknown[] = []
): { data: T | null; error: string | null; loading: boolean; refresh: () => void } {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const fetcherRef = useRef(fetcher);
  fetcherRef.current = fetcher;

  const refresh = () => {
    fetcherRef
      .current()
      .then((next) => {
        setData(next);
        setError(null);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    let alive = true;
    setLoading(true);
    const run = () => {
      fetcherRef
        .current()
        .then((next) => {
          if (!alive) return;
          setData(next);
          setError(null);
        })
        .catch((err: Error) => {
          if (alive) setError(err.message);
        })
        .finally(() => {
          if (alive) setLoading(false);
        });
    };
    run();
    const timer = window.setInterval(run, intervalMs);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return { data, error, loading, refresh };
}
