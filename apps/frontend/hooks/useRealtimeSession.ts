import { useEffect, useRef } from "react";

type MessageHandler = (payload: any) => void;

export const useRealtimeSession = (sessionId: string | null, token: string | null, onMessage?: MessageHandler) => {
  const wsRef = useRef<WebSocket | null>(null);
  const handlerRef = useRef<MessageHandler | undefined>(onMessage);

  useEffect(() => {
    handlerRef.current = onMessage;
  }, [onMessage]);

  useEffect(() => {
    if (!sessionId || !token) return;
    const base = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
    const wsUrl = base.replace("http", "ws");
    const ws = new WebSocket(`${wsUrl}/ws/sessions/${sessionId}?token=${token}`);
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        handlerRef.current?.(data);
      } catch {
        handlerRef.current?.(event.data);
      }
    };
    ws.onerror = () => {
      wsRef.current = null;
    };
    ws.onclose = () => {
      wsRef.current = null;
    };
    wsRef.current = ws;
    return () => ws.close();
  }, [sessionId, token]);

  const send = (message: string) => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
    wsRef.current.send(message);
  };

  return { send };
};
