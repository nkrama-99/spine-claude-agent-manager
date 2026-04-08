import { NextRequest, NextResponse } from "next/server";

const BASE_PREFIX = "/vscode";

async function proxyRequest(request: NextRequest, resolvedParams: { name: string; path?: string[] }) {
  const apiUrl = process.env.API_URL || "http://api:8000";
  const instanceName = resolvedParams.name;
  const pathSegments = resolvedParams.path || [];
  const targetPath = pathSegments.join("/");
  const targetUrl = `${apiUrl}/api/instances/${encodeURIComponent(instanceName)}/vscode/proxy/${targetPath}${request.nextUrl.search}`;

  const headers = new Headers(request.headers);
  headers.delete("host");
  headers.delete("connection");

  try {
    const res = await fetch(targetUrl, {
      method: request.method,
      headers,
      body: request.method !== "GET" && request.method !== "HEAD" ? request.body : undefined,
      // @ts-expect-error duplex needed for streaming body
      duplex: "half",
      redirect: "manual",
    });

    const responseHeaders = new Headers(res.headers);
    responseHeaders.delete("transfer-encoding");

    // Rewrite redirect Location headers to route through our proxy
    if (res.status >= 300 && res.status < 400) {
      const location = responseHeaders.get("location");
      if (location) {
        // Resolve the location relative to the backend URL, then rewrite to our proxy path
        const resolved = new URL(location, targetUrl);
        const backendPrefix = `${apiUrl}/api/instances/${encodeURIComponent(instanceName)}/vscode/proxy`;
        if (resolved.href.startsWith(backendPrefix)) {
          const suffix = resolved.href.slice(backendPrefix.length);
          responseHeaders.set("location", `${BASE_PREFIX}/${encodeURIComponent(instanceName)}${suffix}`);
        }
      }
    }

    return new NextResponse(res.body, {
      status: res.status,
      headers: responseHeaders,
    });
  } catch {
    return NextResponse.json({ error: "Proxy error" }, { status: 502 });
  }
}

export async function GET(request: NextRequest, { params }: { params: Promise<{ name: string; path?: string[] }> }) {
  return proxyRequest(request, await params);
}

export async function POST(request: NextRequest, { params }: { params: Promise<{ name: string; path?: string[] }> }) {
  return proxyRequest(request, await params);
}

export async function PUT(request: NextRequest, { params }: { params: Promise<{ name: string; path?: string[] }> }) {
  return proxyRequest(request, await params);
}

export async function DELETE(request: NextRequest, { params }: { params: Promise<{ name: string; path?: string[] }> }) {
  return proxyRequest(request, await params);
}
