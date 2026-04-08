"use client";

import { useState, useEffect, useCallback } from "react";
import { useParams } from "next/navigation";
import Header from "@/components/Header";
import StatusBadge from "@/components/StatusBadge";
import SessionList from "@/components/SessionList";
import CreateSessionModal from "@/components/CreateSessionModal";
import ConfirmDialog from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import {
  getInstance,
  listSessions,
  listRepos,
  createSession,
  killSession,
  deleteInstance,
  getVSCodeStatus,
  startVSCode,
} from "@/lib/api";
import type { Instance, Session, Repo } from "@/lib/types";
import { Plus, Code, Trash2, Loader2 } from "lucide-react";

export default function InstanceDetailPage() {
  const params = useParams<{ name: string }>();
  const instanceName = decodeURIComponent(params.name);

  const [instance, setInstance] = useState<Instance | null>(null);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [repos, setRepos] = useState<Repo[]>([]);
  const [showCreateSession, setShowCreateSession] = useState(false);
  const [deleteConfirm, setDeleteConfirm] = useState(false);
  const [vsCodeLoading, setVsCodeLoading] = useState(false);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [inst, sess, rp] = await Promise.all([
        getInstance(instanceName),
        listSessions(instanceName),
        listRepos(),
      ]);
      setInstance(inst);
      setSessions(sess);
      setRepos(rp);
    } catch {
      setError("Instance not found");
    }
  }, [instanceName]);

  useEffect(() => {
    refresh();
    const interval = setInterval(refresh, 5000);
    return () => clearInterval(interval);
  }, [refresh]);

  const repo = repos.find((r) => r.key === instance?.repo);

  const handleCreateSession = async (
    sessionType: string,
    prompt?: string
  ) => {
    await createSession(instanceName, sessionType, prompt);
    setShowCreateSession(false);
    refresh();
  };

  const handleKillSession = async (sessionId: string) => {
    await killSession(instanceName, sessionId);
    refresh();
  };

  const handleKillInstance = async () => {
    await deleteInstance(instanceName);
    window.location.href = "/";
  };

  const handleOpenVSCode = async () => {
    setVsCodeLoading(true);
    try {
      const status = await getVSCodeStatus(instanceName);
      if (!status.running) {
        await startVSCode(instanceName);
      }
      window.open(
        `/instances/${encodeURIComponent(instanceName)}/vscode`,
        "_blank"
      );
    } finally {
      setVsCodeLoading(false);
    }
  };

  if (error) {
    return (
      <div className="min-h-screen">
        <Header title="Not Found" backHref="/" backLabel="Instances" />
        <div className="flex items-center justify-center py-24 text-muted-foreground text-sm">
          {error}
        </div>
      </div>
    );
  }

  if (!instance) {
    return (
      <div className="min-h-screen">
        <Header title="Loading..." backHref="/" backLabel="Instances" />
        <div className="flex items-center justify-center py-24">
          <Loader2 className="size-5 animate-spin text-muted-foreground" />
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen">
      <Header
        title={instance.name}
        backHref="/"
        backLabel="Instances"
        actions={
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={handleOpenVSCode}
              disabled={vsCodeLoading}
            >
              {vsCodeLoading ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Code className="size-4" />
              )}
              <span className="hidden sm:inline">VS Code</span>
            </Button>
            <Button size="sm" onClick={() => setShowCreateSession(true)}>
              <Plus className="size-4" />
              <span className="hidden sm:inline">New Session</span>
            </Button>
            <Button
              variant="destructive"
              size="sm"
              onClick={() => setDeleteConfirm(true)}
            >
              <Trash2 className="size-4" />
              <span className="hidden sm:inline">Kill</span>
            </Button>
          </div>
        }
      />
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        <div className="mb-6 flex flex-wrap items-center gap-3">
          <StatusBadge status={instance.status} />
          <Badge variant="secondary">{instance.repo}</Badge>
          {instance.vscode_status === "running" && (
            <Badge variant="outline" className="gap-1.5 border-primary/25 bg-primary/10 text-primary">
              <span className="size-1.5 rounded-full bg-primary" />
              VS Code active
            </Badge>
          )}
        </div>
        <Separator className="mb-6" />
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-sm font-medium text-muted-foreground">
            Sessions ({sessions.length})
          </h2>
        </div>
        <SessionList
          instanceName={instanceName}
          sessions={sessions}
          onKill={handleKillSession}
        />
      </main>
      {repo && (
        <CreateSessionModal
          open={showCreateSession}
          sessionTypes={repo.session_types}
          onClose={() => setShowCreateSession(false)}
          onCreate={handleCreateSession}
        />
      )}
      <ConfirmDialog
        open={deleteConfirm}
        title="Kill Instance"
        message="This will stop and remove the container. All sessions and data will be lost."
        confirmLabel="Kill"
        onConfirm={handleKillInstance}
        onCancel={() => setDeleteConfirm(false)}
      />
    </div>
  );
}
