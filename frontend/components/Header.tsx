"use client";

import Link from "next/link";
import { Button } from "@/components/ui/button";
import { ArrowLeft } from "lucide-react";

interface HeaderProps {
  title: string;
  backHref?: string;
  backLabel?: string;
  actions?: React.ReactNode;
}

export default function Header({
  title,
  backHref,
  backLabel,
  actions,
}: HeaderProps) {
  return (
    <header className="sticky top-0 z-40 border-b border-border/50 bg-background/80 backdrop-blur-sm">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4 sm:px-6">
        <div className="flex items-center gap-2 min-w-0">
          {backHref && (
            <Button
              variant="ghost"
              size="sm"
              render={<Link href={backHref} />}
            >
              <ArrowLeft className="size-4" />
              <span className="hidden sm:inline">{backLabel || "Back"}</span>
            </Button>
          )}
          <h1 className="text-lg font-semibold tracking-tight truncate">
            {title}
          </h1>
        </div>
        {actions && <div className="flex items-center gap-2">{actions}</div>}
      </div>
    </header>
  );
}
