"use client";

import { useState, useEffect } from "react";
import { useParams } from "next/navigation";
import dynamic from "next/dynamic";
import Header from "@/components/Header";
import { Button } from "@/components/ui/button";
import { getSession, killSession } from "@/lib/api";
import type { Session } from "@/lib/types";
import { Square, Loader2 } from "lucide-react";

const TerminalView = dynamic(() => import("@/components/TerminalView"), {
  ssr: false,
  loading: () => (
    <div className="flex items-center justify-center h-full gap-2 text-muted-foreground">
      <Loader2 className="size-4 animate-spin" />
      <span className="text-sm">Loading terminal...</span>
    </div>
  ),
});

export default function SessionPage() {
  const params = useParams<{ name: string; id: string }>();
  const instanceName = decodeURIComponent(params.name);
  const sessionId = decodeURIComponent(params.id);
  const [session, setSession] = useState<Session | null>(null);

  useEffect(() => {
    getSession(instanceName, sessionId).then(setSession).catch(() => {});
  }, [instanceName, sessionId]);

  useEffect(() => {
    if (session) {
      document.title = `${session.session_type} - ${instanceName}`;
    }
  }, [session, instanceName]);

  const handleKill = async () => {
    await killSession(instanceName, sessionId);
    const updated = await getSession(instanceName, sessionId);
    setSession(updated);
  };

  return (
    <div className="h-screen flex flex-col">
      <Header
        title={session?.session_type || "Session"}
        backHref={`/instances/${encodeURIComponent(instanceName)}`}
        backLabel={instanceName}
        actions={
          session?.status === "running" ? (
            <Button variant="destructive" size="sm" onClick={handleKill}>
              <Square className="size-3.5" />
              Kill
            </Button>
          ) : null
        }
      />
      <div className="flex-1 bg-[#0d1117] p-1">
        <TerminalView instanceName={instanceName} sessionId={sessionId} />
      </div>
    </div>
  );
}
