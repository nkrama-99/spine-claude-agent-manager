"use client";

import { useEffect } from "react";
import { useParams } from "next/navigation";
import dynamic from "next/dynamic";
import Header from "@/components/Header";
import { Loader2 } from "lucide-react";

const VSCodeView = dynamic(() => import("@/components/VSCodeView"), {
  ssr: false,
  loading: () => (
    <div className="flex flex-col items-center justify-center h-full gap-3 text-muted-foreground">
      <Loader2 className="size-5 animate-spin" />
      <span className="text-sm">Loading VS Code...</span>
    </div>
  ),
});

export default function VSCodePage() {
  const params = useParams<{ name: string }>();
  const instanceName = decodeURIComponent(params.name);

  useEffect(() => {
    document.title = `VS Code - ${instanceName}`;
  }, [instanceName]);

  return (
    <div className="h-screen flex flex-col">
      <Header
        title="VS Code"
        backHref={`/instances/${encodeURIComponent(instanceName)}`}
        backLabel={instanceName}
      />
      <div className="flex-1">
        <VSCodeView instanceName={instanceName} />
      </div>
    </div>
  );
}
