"use client";

import { useState, useEffect } from "react";
import { getVSCodeStatus, startVSCode } from "@/lib/api";
import { Loader2 } from "lucide-react";

interface VSCodeViewProps {
  instanceName: string;
}

export default function VSCodeView({ instanceName }: VSCodeViewProps) {
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;

    async function waitForVSCode() {
      try {
        const status = await getVSCodeStatus(instanceName);
        if (!status.running) {
          await startVSCode(instanceName);
        }
        for (let i = 0; i < 30; i++) {
          if (cancelled) return;
          const s = await getVSCodeStatus(instanceName);
          if (s.running) {
            setReady(true);
            return;
          }
          await new Promise((r) => setTimeout(r, 1000));
        }
        setError("VS Code failed to start within 30 seconds");
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to connect to VS Code");
      }
    }

    waitForVSCode();
    return () => {
      cancelled = true;
    };
  }, [instanceName]);

  if (error) {
    return (
      <div className="flex items-center justify-center h-full text-destructive text-sm">
        {error}
      </div>
    );
  }

  if (!ready) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-3 text-muted-foreground">
        <Loader2 className="size-5 animate-spin" />
        <span className="text-sm">Starting VS Code...</span>
      </div>
    );
  }

  return (
    <iframe
      src={`/vscode/${encodeURIComponent(instanceName)}/`}
      className="size-full border-0"
      allow="clipboard-read; clipboard-write"
    />
  );
}
