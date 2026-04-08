export interface SessionTypeInfo {
  command: string[];
  description: string;
}

export interface Repo {
  key: string;
  url: string;
  description: string;
  branch: string;
  session_types: Record<string, SessionTypeInfo>;
}

export interface Instance {
  name: string;
  container_name: string;
  status: string;
  repo: string;
  created_at: string | null;
  vscode_status: string | null;
  container_ip: string | null;
}

export interface Session {
  id: string;
  session_type: string;
  status: string;
  created_at: string;
}

export interface SessionOutput {
  output: string;
}

export interface VSCodeStatus {
  running: boolean;
  status: string;
}
