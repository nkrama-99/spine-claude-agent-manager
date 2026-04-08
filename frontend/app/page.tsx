"use client";

import { useState, useEffect, useCallback } from "react";
import Header from "@/components/Header";
import InstanceCard from "@/components/InstanceCard";
import CreateInstanceModal from "@/components/CreateInstanceModal";
import ConfirmDialog from "@/components/ConfirmDialog";
import { Button } from "@/components/ui/button";
import {
  listInstances,
  listRepos,
  createInstance,
  deleteInstance,
} from "@/lib/api";
import type { Instance, Repo } from "@/lib/types";
import { Plus, Box, Loader2 } from "lucide-react";

export default function HomePage() {
  const [instances, setInstances] = useState<Instance[]>([]);
  const [repos, setRepos] = useState<Repo[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [killTarget, setKillTarget] = useState<string | null>(null);
  const [initialLoading, setInitialLoading] = useState(true);

  const refresh = useCallback(async () => {
    const [inst, rp] = await Promise.all([listInstances(), listRepos()]);
    setInstances(inst);
    setRepos(rp);
  }, []);

  useEffect(() => {
    refresh().finally(() => setInitialLoading(false));
    const interval = setInterval(refresh, 5000);
    return () => clearInterval(interval);
  }, [refresh]);

  const handleCreate = async (name: string, repo: string) => {
    await createInstance(name, repo);
    setShowCreate(false);
    refresh();
  };

  const handleKillInstance = async () => {
    if (!killTarget) return;
    await deleteInstance(killTarget);
    setKillTarget(null);
    refresh();
  };

  return (
    <div className="min-h-screen">
      <Header
        title="Spine"
        actions={
          <Button onClick={() => setShowCreate(true)}>
            <Plus className="size-4" />
            <span className="hidden sm:inline">New Instance</span>
          </Button>
        }
      />
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {initialLoading ? (
          <div className="flex flex-col items-center justify-center py-24">
            <Loader2 className="size-6 animate-spin text-muted-foreground" />
            <p className="mt-3 text-sm text-muted-foreground">
              Loading instances...
            </p>
          </div>
        ) : instances.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-24 text-center">
            <div className="rounded-full bg-muted p-4 mb-4">
              <Box className="size-8 text-muted-foreground" />
            </div>
            <h2 className="text-lg font-medium mb-1">No instances yet</h2>
            <p className="text-sm text-muted-foreground mb-6">
              Create one to spin up a development container.
            </p>
            <Button onClick={() => setShowCreate(true)}>
              <Plus className="size-4" />
              New Instance
            </Button>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {instances.map((inst) => (
              <InstanceCard
                key={inst.container_name}
                instance={inst}
                onKill={setKillTarget}
              />
            ))}
          </div>
        )}
      </main>
      <CreateInstanceModal
        open={showCreate}
        repos={repos}
        onClose={() => setShowCreate(false)}
        onCreate={handleCreate}
      />
      <ConfirmDialog
        open={!!killTarget}
        title="Kill Instance"
        message="This will stop and remove the container. All sessions and data will be lost."
        confirmLabel="Kill"
        onConfirm={handleKillInstance}
        onCancel={() => setKillTarget(null)}
      />
    </div>
  );
}
