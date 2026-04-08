"use client";

import { useState } from "react";
import Link from "next/link";
import type { Session } from "@/lib/types";
import { Button } from "@/components/ui/button";
import StatusBadge from "./StatusBadge";
import { ArrowRight, Square, Loader2 } from "lucide-react";

interface SessionListProps {
  instanceName: string;
  sessions: Session[];
  onKill: (sessionId: string) => Promise<void> | void;
}

export default function SessionList({
  instanceName,
  sessions,
  onKill,
}: SessionListProps) {
  const [killingId, setKillingId] = useState<string | null>(null);

  const handleKill = async (id: string) => {
    setKillingId(id);
    try {
      await onKill(id);
    } finally {
      setKillingId(null);
    }
  };

  if (sessions.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-border/60 px-6 py-10 text-center text-sm text-muted-foreground">
        No sessions yet. Create one to get started.
      </div>
    );
  }

  return (
    <div className="divide-y divide-border/50 rounded-xl border border-border/60 overflow-hidden">
      {sessions.map((session) => {
        const encodedInstance = encodeURIComponent(instanceName);
        const encodedId = encodeURIComponent(session.id);
        return (
          <div
            key={session.id}
            className="flex flex-col gap-3 p-4 transition-colors hover:bg-muted/30 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex flex-col gap-1.5 sm:flex-row sm:items-center sm:gap-3">
              <Link
                href={`/instances/${encodedInstance}/sessions/${encodedId}`}
                className="font-medium font-mono text-sm hover:text-primary transition-colors"
              >
                {session.session_type}
              </Link>
              <StatusBadge status={session.status} />
              <span className="text-xs text-muted-foreground">
                {new Date(session.created_at).toLocaleTimeString(undefined, {
                  hour: "2-digit",
                  minute: "2-digit",
                })}
              </span>
            </div>
            <div className="flex items-center gap-1.5">
              <Button
                variant="ghost"
                size="sm"
                render={<Link href={`/instances/${encodedInstance}/sessions/${encodedId}`} />}
              >
                Open
                <ArrowRight className="size-3.5" />
              </Button>
              {session.status === "running" && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => handleKill(session.id)}
                  disabled={killingId === session.id}
                  className="text-warning hover:text-warning"
                >
                  {killingId === session.id ? (
                    <Loader2 className="size-3.5 animate-spin" />
                  ) : (
                    <Square className="size-3.5" />
                  )}
                  Kill
                </Button>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
