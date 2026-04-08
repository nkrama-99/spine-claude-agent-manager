"use client";

import { useEffect, useRef, useCallback } from "react";
import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import "@xterm/xterm/css/xterm.css";
import { getSessionOutput, resizeSession } from "@/lib/api";

interface TerminalViewProps {
  instanceName: string;
  sessionId: string;
}

export default function TerminalView({
  instanceName,
  sessionId,
}: TerminalViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const termRef = useRef<Terminal | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const fitRef = useRef<FitAddon | null>(null);
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const connect = useCallback(() => {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws/instances/${encodeURIComponent(instanceName)}/sessions/${encodeURIComponent(sessionId)}`;
    const ws = new WebSocket(wsUrl);
    ws.binaryType = "arraybuffer";

    ws.onmessage = (event) => {
      const data =
        event.data instanceof ArrayBuffer
          ? new Uint8Array(event.data)
          : new TextEncoder().encode(event.data);
      termRef.current?.write(data);
    };

    ws.onclose = () => {
      termRef.current?.writeln(
        "\r\n\x1b[33m[Disconnected -- reconnecting...]\x1b[0m"
      );
      reconnectTimer.current = setTimeout(() => {
        if (termRef.current) connect();
      }, 2000);
    };

    wsRef.current = ws;
  }, [instanceName, sessionId]);

  useEffect(() => {
    if (!containerRef.current) return;

    const term = new Terminal({
      theme: {
        background: "#0d1117",
        foreground: "#e6edf3",
        cursor: "#e6edf3",
        selectionBackground: "#1f6feb40",
        black: "#484f58",
        red: "#ff7b72",
        green: "#3fb950",
        yellow: "#d29922",
        blue: "#58a6ff",
        magenta: "#bc8cff",
        cyan: "#39d353",
        white: "#b1bac4",
      },
      fontSize: 14,
      fontFamily: "'JetBrains Mono', 'Fira Code', 'Cascadia Code', Menlo, monospace",
      cursorBlink: true,
      convertEol: true,
    });

    const fit = new FitAddon();
    term.loadAddon(fit);
    term.open(containerRef.current);
    fit.fit();

    termRef.current = term;
    fitRef.current = fit;

    term.onData((data) => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(new TextEncoder().encode(data));
      }
    });

    getSessionOutput(instanceName, sessionId)
      .then((output) => {
        if (output.output) {
          term.write(output.output);
        }
        connect();
      })
      .catch(() => {
        connect();
      });

    const observer = new ResizeObserver(() => {
      fit.fit();
      const dims = fit.proposeDimensions();
      if (dims) {
        resizeSession(instanceName, sessionId, dims.cols, dims.rows).catch(
          () => {}
        );
      }
    });
    observer.observe(containerRef.current);

    return () => {
      observer.disconnect();
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current);
      wsRef.current?.close();
      term.dispose();
    };
  }, [instanceName, sessionId, connect]);

  return <div ref={containerRef} className="xterm-container size-full" />;
}
