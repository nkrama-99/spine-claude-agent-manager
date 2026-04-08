import { NextRequest, NextResponse } from "next/server";

export function middleware(request: NextRequest) {
  const apiUrl = process.env.API_URL || "http://api:8000";
  const { pathname, search } = request.nextUrl;

  // Proxy /api/* and /ws/* to FastAPI backend at runtime
  if (pathname.startsWith("/api/") || pathname.startsWith("/ws/")) {
    const target = `${apiUrl}${pathname}${search}`;
    return NextResponse.rewrite(new URL(target));
  }

  // Proxy VS Code WebSocket upgrades to the backend
  if (pathname.startsWith("/vscode/") && request.headers.get("upgrade") === "websocket") {
    const match = pathname.match(/^\/vscode\/([^/]+)\/(.*)/);
    if (match) {
      const [, name, rest] = match;
      const target = `${apiUrl}/ws/instances/${name}/vscode/${rest}${search}`;
      return NextResponse.rewrite(new URL(target));
    }
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/api/:path*", "/ws/:path*", "/vscode/:path*"],
};
