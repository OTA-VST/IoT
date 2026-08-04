import { useEffect, useRef, useCallback } from "react";

export type WsEvent = { type: string; data?: unknown };
type MessageHandler = (event: WsEvent) => void;

/**
 * Connects to the api-server WebSocket at /ws and calls onMessage on each
 * server-pushed event. Automatically reconnects on close/error (3 s back-off).
 */
export function useWebSocket(onMessage: MessageHandler): void {
  const wsRef = useRef<WebSocket | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  // Keep a stable ref to the latest handler so reconnect doesn't need to change deps
  const handlerRef = useRef<MessageHandler>(onMessage);
  handlerRef.current = onMessage;

  const connect = useCallback(() => {
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const url = `${proto}://${window.location.host}/ws`;
    const socket = new WebSocket(url);
    wsRef.current = socket;

    socket.onmessage = (ev) => {
      try {
        const parsed: WsEvent = JSON.parse(ev.data);
        if (parsed.type !== "ping") handlerRef.current(parsed);
      } catch {
        // ignore malformed frames
      }
    };

    socket.onclose = () => {
      timerRef.current = setTimeout(connect, 3000);
    };

    socket.onerror = () => {
      socket.close(); // triggers onclose → reconnect
    };
  }, []); // no deps — connect itself never changes

  useEffect(() => {
    connect();
    return () => {
      wsRef.current?.close();
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, [connect]);
}
