"use client";

import { useEffect, useRef, useState } from "react";
import type { FeedEvent } from "./types";

const WS_BASE = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws";
// Browsers can't set headers on a WebSocket, so the API key (when configured)
// is passed as a ?key= query token, which the backend validates.
const API_KEY = process.env.NEXT_PUBLIC_API_KEY || "";
const WS_URL = API_KEY
  ? `${WS_BASE}${WS_BASE.includes("?") ? "&" : "?"}key=${encodeURIComponent(API_KEY)}`
  : WS_BASE;

export type ConnState = "connecting" | "open" | "closed";

interface FeedItem extends FeedEvent {
  id: number;
  ts: number;
}

/**
 * Subscribe to the backend's live activity feed.
 *
 * Auto-reconnects with backoff so the dashboard survives a backend restart.
 * Returns the rolling list of events (most recent last) plus connection state.
 */
export function useFeed(max = 500) {
  const [events, setEvents] = useState<FeedItem[]>([]);
  const [state, setState] = useState<ConnState>("connecting");
  const counter = useRef(0);
  const retry = useRef(0);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let closed = false;

    const connect = () => {
      setState("connecting");
      ws = new WebSocket(WS_URL);

      ws.onopen = () => {
        retry.current = 0;
        setState("open");
      };

      ws.onmessage = (e) => {
        try {
          const data = JSON.parse(e.data) as FeedEvent;
          setEvents((prev) => {
            const next = [
              ...prev,
              { ...data, id: counter.current++, ts: Date.now() },
            ];
            return next.length > max ? next.slice(next.length - max) : next;
          });
        } catch {
          /* ignore malformed frames */
        }
      };

      ws.onclose = () => {
        setState("closed");
        if (closed) return;
        const delay = Math.min(1000 * 2 ** retry.current, 10000);
        retry.current += 1;
        timer = setTimeout(connect, delay);
      };

      ws.onerror = () => ws?.close();
    };

    connect();

    return () => {
      closed = true;
      if (timer) clearTimeout(timer);
      ws?.close();
    };
  }, [max]);

  const clear = () => setEvents([]);
  return { events, state, clear };
}
