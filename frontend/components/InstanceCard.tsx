"use client";

import Link from "next/link";
import { Card, CardHeader, CardContent, CardFooter } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import StatusBadge from "./StatusBadge";
import type { Instance } from "@/lib/types";
import { ArrowRight, Square, Clock } from "lucide-react";

interface InstanceCardProps {
  instance: Instance;
  onKill: (containerName: string) => void;
}

export default function InstanceCard({ instance, onKill }: InstanceCardProps) {
  const encodedName = encodeURIComponent(instance.container_name);

  return (
    <Card className="group transition-all hover:ring-primary/30">
      <CardHeader>
        <div className="flex items-start justify-between gap-2">
          <Link
            href={`/instances/${encodedName}`}
            className="truncate font-semibold tracking-tight transition-colors hover:text-primary"
          >
            {instance.name}
          </Link>
          <StatusBadge status={instance.status} />
        </div>
      </CardHeader>
      <CardContent>
        <Badge variant="secondary" className="text-xs">
          {instance.repo}
        </Badge>
        {instance.created_at && (
          <div className="mt-2 flex items-center gap-1.5 text-xs text-muted-foreground">
            <Clock className="size-3" />
            {new Date(instance.created_at).toLocaleDateString(undefined, {
              month: "short",
              day: "numeric",
              hour: "2-digit",
              minute: "2-digit",
            })}
          </div>
        )}
      </CardContent>
      <CardFooter className="justify-between">
        <Button
          variant="ghost"
          size="sm"
          onClick={(e) => {
            e.preventDefault();
            onKill(instance.container_name);
          }}
          className="text-destructive hover:text-destructive"
        >
          <Square className="size-3.5" />
          <span className="sr-only sm:not-sr-only">Kill</span>
        </Button>
        <Button
          variant="ghost"
          size="sm"
          render={<Link href={`/instances/${encodedName}`} />}
        >
          Open
          <ArrowRight className="size-3.5" />
        </Button>
      </CardFooter>
    </Card>
  );
}
