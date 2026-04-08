import type { Repo, Instance, Session, SessionOutput, VSCodeStatus } from "./types";

const BASE = "";

async function fetchJSON<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${url}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status}: ${text}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export async function listRepos(): Promise<Repo[]> {
  return fetchJSON("/api/repos");
}

export async function listInstances(): Promise<Instance[]> {
  return fetchJSON("/api/instances");
}

export async function getInstance(name: string): Promise<Instance> {
  return fetchJSON(`/api/instances/${encodeURIComponent(name)}`);
}

export async function createInstance(name: string, repo: string): Promise<Instance> {
  return fetchJSON("/api/instances", {
    method: "POST",
    body: JSON.stringify({ name, repo }),
  });
}

export async function deleteInstance(name: string): Promise<void> {
  return fetchJSON(`/api/instances/${encodeURIComponent(name)}`, { method: "DELETE" });
}

export async function listSessions(instanceName: string): Promise<Session[]> {
  return fetchJSON(`/api/instances/${encodeURIComponent(instanceName)}/sessions`);
}

export async function createSession(
  instanceName: string,
  sessionType: string,
  prompt?: string
): Promise<Session> {
  return fetchJSON(`/api/instances/${encodeURIComponent(instanceName)}/sessions`, {
    method: "POST",
    body: JSON.stringify({ session_type: sessionType, ...(prompt ? { prompt } : {}) }),
  });
}

export async function getSession(instanceName: string, sessionId: string): Promise<Session> {
  return fetchJSON(
    `/api/instances/${encodeURIComponent(instanceName)}/sessions/${encodeURIComponent(sessionId)}`
  );
}

export async function getSessionOutput(instanceName: string, sessionId: string): Promise<SessionOutput> {
  return fetchJSON(
    `/api/instances/${encodeURIComponent(instanceName)}/sessions/${encodeURIComponent(sessionId)}/output`
  );
}

export async function killSession(instanceName: string, sessionId: string): Promise<void> {
  return fetchJSON(
    `/api/instances/${encodeURIComponent(instanceName)}/sessions/${encodeURIComponent(sessionId)}/kill`,
    { method: "POST" }
  );
}

export async function deleteSession(instanceName: string, sessionId: string): Promise<void> {
  return fetchJSON(
    `/api/instances/${encodeURIComponent(instanceName)}/sessions/${encodeURIComponent(sessionId)}`,
    { method: "DELETE" }
  );
}

export async function resizeSession(
  instanceName: string,
  sessionId: string,
  cols: number,
  rows: number
): Promise<void> {
  return fetchJSON(
    `/api/instances/${encodeURIComponent(instanceName)}/sessions/${encodeURIComponent(sessionId)}/resize`,
    { method: "POST", body: JSON.stringify({ cols, rows }) }
  );
}

export async function getVSCodeStatus(instanceName: string): Promise<VSCodeStatus> {
  return fetchJSON(`/api/instances/${encodeURIComponent(instanceName)}/vscode/status`);
}

export async function startVSCode(instanceName: string): Promise<void> {
  return fetchJSON(`/api/instances/${encodeURIComponent(instanceName)}/vscode/start`, {
    method: "POST",
  });
}
