"use client";

import { useState, useEffect } from "react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogClose,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { Repo } from "@/lib/types";
import { Loader2 } from "lucide-react";

interface CreateInstanceModalProps {
  open: boolean;
  repos: Repo[];
  onClose: () => void;
  onCreate: (name: string, repo: string) => Promise<void> | void;
}

export default function CreateInstanceModal({
  open,
  repos,
  onClose,
  onCreate,
}: CreateInstanceModalProps) {
  const [name, setName] = useState("");
  const [repo, setRepo] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (open) {
      setName("");
      setRepo(repos.length > 0 ? repos[0].key : "");
      setError("");
      setLoading(false);
    }
    // Only reset when the dialog opens, not when repos refreshes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) {
      setError("Name is required");
      return;
    }
    if (!/^[a-zA-Z0-9][a-zA-Z0-9._-]*$/.test(trimmed)) {
      setError(
        "Must start with alphanumeric, then alphanumeric, dots, dashes, or underscores"
      );
      return;
    }
    if (trimmed.length > 63) {
      setError("Name must be 63 characters or less");
      return;
    }
    if (!repo) {
      setError("Please select a repository");
      return;
    }
    setError("");
    setLoading(true);
    try {
      await onCreate(trimmed, repo);
    } catch {
      setError("Failed to create instance");
      setLoading(false);
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(isOpen) => {
        if (!isOpen && !loading) onClose();
      }}
    >
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>New Instance</DialogTitle>
          <DialogDescription>
            Create a new development container from a repository.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="grid gap-4">
          <div className="grid gap-2">
            <Label htmlFor="instance-name">Name</Label>
            <Input
              id="instance-name"
              placeholder="my-instance"
              value={name}
              onChange={(e) => {
                setName(e.target.value);
                setError("");
              }}
              disabled={loading}
              autoComplete="off"
              autoFocus
            />
          </div>
          <div className="grid gap-2">
            <Label>Repository</Label>
            <Select
              value={repo}
              onValueChange={(v) => v && setRepo(v)}
              disabled={loading}
            >
              <SelectTrigger className="w-full">
                <SelectValue placeholder="Select a repository" />
              </SelectTrigger>
              <SelectContent>
                {repos.map((r) => (
                  <SelectItem key={r.key} value={r.key}>
                    {r.key}
                    {r.description && (
                      <span className="text-muted-foreground">
                        {" "}
                        &mdash; {r.description}
                      </span>
                    )}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <DialogFooter>
            <DialogClose
              render={<Button variant="outline" />}
              disabled={loading}
            >
              Cancel
            </DialogClose>
            <Button type="submit" disabled={loading}>
              {loading && <Loader2 className="size-4 animate-spin" />}
              {loading ? "Creating..." : "Create"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
