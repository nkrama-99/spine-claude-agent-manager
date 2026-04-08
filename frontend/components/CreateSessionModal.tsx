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
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import type { SessionTypeInfo } from "@/lib/types";
import { Loader2 } from "lucide-react";

interface CreateSessionModalProps {
  open: boolean;
  sessionTypes: Record<string, SessionTypeInfo>;
  onClose: () => void;
  onCreate: (sessionType: string, prompt?: string) => Promise<void> | void;
}

export default function CreateSessionModal({
  open,
  sessionTypes,
  onClose,
  onCreate,
}: CreateSessionModalProps) {
  const keys = Object.keys(sessionTypes);
  const [selected, setSelected] = useState(keys[0] || "");
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (open) {
      setSelected(keys[0] || "");
      setPrompt("");
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const isClaudeType =
    selected && sessionTypes[selected]?.command[0]?.includes("claude");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      await onCreate(
        selected,
        isClaudeType && prompt.trim() ? prompt.trim() : undefined
      );
    } catch {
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
          <DialogTitle>New Session</DialogTitle>
          <DialogDescription>
            Choose a session type to launch in this instance.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="grid gap-4">
          <div className="grid gap-2">
            <Label>Session Type</Label>
            <div className="grid gap-2">
              {Object.entries(sessionTypes).map(([key, info]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setSelected(key)}
                  disabled={loading}
                  className={cn(
                    "flex flex-col items-start gap-0.5 rounded-lg border p-3 text-left text-sm transition-colors disabled:opacity-50",
                    selected === key
                      ? "border-primary bg-primary/5 ring-1 ring-primary/20"
                      : "border-border hover:border-muted-foreground/30 hover:bg-muted/30"
                  )}
                >
                  <span className="font-medium">{key}</span>
                  <span className="text-xs text-muted-foreground">
                    {info.description}
                  </span>
                </button>
              ))}
            </div>
          </div>
          {isClaudeType && (
            <div className="grid gap-2">
              <Label htmlFor="session-prompt">
                Initial prompt{" "}
                <span className="text-muted-foreground font-normal">
                  (optional)
                </span>
              </Label>
              <Textarea
                id="session-prompt"
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="e.g., Fix the auth bug in login.py"
                rows={3}
                disabled={loading}
              />
            </div>
          )}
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
