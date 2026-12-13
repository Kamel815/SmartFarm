import React, { createContext, useContext, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { WS_BASE } from "../services/api";
import { useAuth } from "./AuthContext";

interface RealtimeContextValue {
  wsConnected: boolean;
  lastEvent: { event: string; data: Record<string, unknown>; at: string } | null;
}

const RealtimeContext = createContext<RealtimeContextValue>({ wsConnected: false, lastEvent: null });

export const RealtimeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [wsConnected, setWsConnected] = useState(false);
  const [lastEvent, setLastEvent] = useState<RealtimeContextValue["lastEvent"]>(null);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const token = localStorage.getItem("smartfarm_token");
    if (!user || !token) {
      setWsConnected(false);
      return;
    }

    let closedByCleanup = false;
    const connect = () => {
      const ws = new WebSocket(`${WS_BASE}/ws/live?token=${encodeURIComponent(token)}`);
      wsRef.current = ws;
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => {
        setWsConnected(false);
        if (!closedByCleanup) {
          setTimeout(connect, 4000);
        }
      };
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data) as { event: string; data: Record<string, unknown> };
          if (msg.event === "pong") return;
          setLastEvent({ event: msg.event, data: msg.data, at: new Date().toISOString() });
          queryClient.invalidateQueries({ queryKey: ["dashboard"] });
          queryClient.invalidateQueries({ queryKey: ["sensors"] });
          queryClient.invalidateQueries({ queryKey: ["robots"] });
          queryClient.invalidateQueries({ queryKey: ["notifications"] });
        } catch {
          // ignore malformed messages
        }
      };
    };

    connect();
    const pingTimer = setInterval(() => {
      if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
        wsRef.current.send("ping");
      }
    }, 25000);

    return () => {
      closedByCleanup = true;
      clearInterval(pingTimer);
      wsRef.current?.close();
    };
  }, [user, queryClient]);

  return (
    <RealtimeContext.Provider value={{ wsConnected, lastEvent }}>
      {children}
    </RealtimeContext.Provider>
  );
};

export function useRealtime(): RealtimeContextValue {
  return useContext(RealtimeContext);
}
