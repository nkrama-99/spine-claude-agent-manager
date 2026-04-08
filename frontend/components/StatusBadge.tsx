import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

const statusStyles: Record<string, { badge: string; dot: string }> = {
  running: {
    badge: "border-success/25 bg-success/10 text-success",
    dot: "bg-success",
  },
  stopped: {
    badge: "border-destructive/25 bg-destructive/10 text-destructive",
    dot: "bg-destructive",
  },
  exited: {
    badge: "border-muted-foreground/25 bg-muted-foreground/10 text-muted-foreground",
    dot: "bg-muted-foreground",
  },
  starting: {
    badge: "border-warning/25 bg-warning/10 text-warning",
    dot: "bg-warning animate-pulse",
  },
  created: {
    badge: "border-primary/25 bg-primary/10 text-primary",
    dot: "bg-primary",
  },
};

export default function StatusBadge({ status }: { status: string }) {
  const style = statusStyles[status] ?? statusStyles.exited;
  return (
    <Badge variant="outline" className={cn("gap-1.5 font-medium", style.badge)}>
      <span className={cn("size-1.5 rounded-full", style.dot)} />
      {status}
    </Badge>
  );
}
