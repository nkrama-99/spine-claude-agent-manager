# Spine Web — Major Rehaul Design Spec

## Overview

Rehaul of Spine Web from a vanilla JS + FastAPI monolith into a Next.js + FastAPI two-service architecture. Adds persistent terminal sessions with full history, code-server (VS Code in browser) per container instance, proper page-based routing, and improved session lifecycle management.

## Goals

1. Multi-page UI with URL-based navigation (Next.js App Router)
2. Full session output persistence via file-backed logging
3. VS Code (code-server) integration per container instance
4. Session close vs kill semantics — closing a view doesn't terminate the process
5. All container instances and sessions survive browser refreshes and app restarts
6. Clean single-port architecture — user hits one URL, everything works
7. Dark mode throughout — all pages, modals, and components use a dark theme consistently

## Architecture

### Three-Layer System

```
Browser (port 9000)
    |
    v
Next.js (port 3000 internal, exposed as 9000)
    |-- Pages: /, /instances/[name], /instances/[name]/sessions/[id], /instances/[name]/vscode
    |-- next.config.ts rewrites: /api/* -> http://api:8000/api/*
    |-- Custom server or API route: /vscode/[name]/* -> container_ip:8080
    |-- WebSocket proxy: /ws/* -> http://api:8000/ws/*
    |
    v
FastAPI (port 8000 internal, not exposed to host)
    |-- REST API: repos, instances, sessions CRUD
    |-- WebSocket: PTY bridge for terminal sessions
    |-- Services: InstanceManager, DockerManager, SessionStore
    |
    v
Docker Engine
    |-- Dev containers (from base image)
        |-- Cloned repo at /workspace/{repo}
        |-- code-server on port 8080 (internal)
        |-- Session log files at /tmp/spine-sessions/{session_id}.log
        |-- Session processes (bash, claude, custom)
```

### Docker Compose

```yaml
services:
  web:
    build:
      context: .
      dockerfile: docker/Dockerfile.web
    ports:
      - "9000:3000"
    environment:
      - API_URL=http://api:8000
    depends_on:
      - api

  api:
    build:
      context: .
      dockerfile: docker/Dockerfile.api
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
      - ./config.yaml:/app/config.yaml:ro
    environment:
      - CONFIG_PATH=/app/config.yaml
    env_file: ./.env
    restart: unless-stopped
```

- `web` service: Next.js, the front door. Only port exposed to host.
- `api` service: FastAPI, internal only. Accessed by `web` via Docker network.
- Both share the same Docker compose network.

## Pages & Routing

### URL Structure

| Route | Page | Browser Tab Title |
|-------|------|-------------------|
| `/` | Landing — all container instances | `Spine` |
| `/instances/[name]` | Instance detail — sessions + VS Code | `{name} — Spine` |
| `/instances/[name]/sessions/[id]` | Full-screen terminal | `{session_type} — {name}` |
| `/instances/[name]/vscode` | Full-screen VS Code | `VS Code — {name}` |

### Landing Page (`/`)

- Grid of instance cards showing: name, repo, status (running/exited), created date, session count
- "New Instance" button opens a modal with repo picker dropdown + name input
- Delete button per instance (with confirmation dialog)
- Click instance card navigates to `/instances/[name]`

### Instance Detail (`/instances/[name]`)

- Header: instance name, repo info, status badge
- Session list: all sessions with type, status (running/stopped/exited), created date
- Per-session actions:
  - "Open" — opens `/instances/[name]/sessions/[id]` in a new browser tab
  - "Kill" — terminates the process, marks as stopped, log preserved
- "New Session" button — pick session type from repo's configured types
- "Open VS Code" button — navigates to `/instances/[name]/vscode`
- Delete instance button (with confirmation)

### Session Terminal (`/instances/[name]/sessions/[id]`)

- Full viewport xterm.js terminal
- Minimal header: back link, session type label, kill button
- On load: fetches full log history, then opens WebSocket for live stream
- Reconnects automatically with exponential backoff
- Resize events sent to backend on window resize

### VS Code View (`/instances/[name]/vscode`)

- Full viewport iframe to code-server via reverse proxy
- Minimal header: back link, instance name
- Loading indicator while code-server starts up

## Session Persistence — File-Backed Logging

### How It Works

Each session's PTY output is written to a log file inside the dev container at `/tmp/spine-sessions/{session_id}.log`.

The backend `SessionRelay` reads from the Docker exec socket and:
1. Appends all output to the log file (via a secondary `docker exec` write or direct socket pipe)
2. Forwards to any connected WebSocket client

### Session Lifecycle

| Action | What Happens | Process | Log File | Session in List |
|--------|-------------|---------|----------|-----------------|
| Create | exec starts, relay begins reading | Running | Writing | Visible |
| Browser connects | Full log streamed, then live | Running | Writing | Visible |
| Browser disconnects | Relay keeps reading | Running | Writing | Visible |
| Browser reconnects | Full log re-streamed, then live | Running | Writing | Visible |
| Close (UI) | Browser tab closes | Running | Writing | Visible |
| Kill | Signal sent, process stops | Stopped | Preserved | Visible (stopped) |
| Process exits on its own | Relay detects exit | Exited | Preserved | Visible (exited) |
| Delete session | Metadata removed | N/A | Cleaned up | Removed |

### Session Statuses

- `running` — process alive, relay active, log file growing
- `stopped` — user killed it, log preserved for review
- `exited` — process exited on its own, log preserved

### Reconnection Flow

1. Page loads, fetch session metadata from REST API
2. `GET /api/instances/{name}/sessions/{id}/output` returns full log file contents
3. Write log contents to xterm.js terminal
4. Open WebSocket for live streaming from this point forward
5. On disconnect: show reconnection banner, exponential backoff (1s to 30s)
6. On reconnect: fetch any new log data since last byte received, then resume live

### Backend Implementation

- In-memory ring buffer is removed from `SessionStore`
- `SessionStore` tracks metadata only: id, type, status, exec_id, created_at
- `SessionRelay` writes output to log file by teeing the PTY socket read: data read from the exec socket is written both to the log file (via a persistent `docker exec tee -a /tmp/spine-sessions/{id}.log` process started alongside the session) and to any connected WebSocket
- The log file write process is started when the session is created and runs for the session's lifetime
- New output endpoint returns log file content by reading from the container: `docker exec cat /tmp/spine-sessions/{id}.log`
- On app restart, `discover()` scans for existing log files and running exec processes to reconstruct session state

## Code-Server Integration

### Base Image Changes

`Dockerfile.base` updated to install code-server:

```dockerfile
# Install code-server
RUN curl -fsSL https://code-server.dev/install.sh | sh
```

### Starting Code-Server

After container instance creation (repo clone + setup commands complete), the backend starts code-server:

```bash
docker exec -d {container} code-server \
  --bind-addr 0.0.0.0:8080 \
  --auth none \
  --disable-telemetry \
  /workspace/{repo}
```

- `--auth none` — no login screen (local dev tool)
- `--bind-addr 0.0.0.0:8080` — listen on all interfaces inside container
- Port 8080 is internal to the container, not exposed to host

### Reverse Proxy

Next.js handles the proxy chain:

```
GET /vscode/{instance}/path/to/resource
  -> Next.js catches via catch-all route or middleware
  -> Resolves container IP from FastAPI: GET /api/instances/{name}
  -> Proxies to http://{container_ip}:8080/path/to/resource
  -> WebSocket upgrade handled for code-server's live features
```

Implementation uses `http-proxy` Node.js library in a Next.js custom API route handler:

- Catch-all route at `app/vscode/[name]/[...path]/route.ts`
- Handles both HTTP and WebSocket upgrade
- Strips `/vscode/{name}` prefix before forwarding
- Sets required proxy headers: `Host`, `Upgrade`, `Connection`, `X-Real-IP`, `X-Forwarded-For`, `X-Forwarded-Proto`

### VS Code Status

New backend endpoints:
- `GET /api/instances/{name}/vscode/status` — returns `{ running: bool, port: 8080 }`
- `POST /api/instances/{name}/vscode/start` — starts code-server if not running

On `discover()`, backend checks if code-server is running in each container and restarts it if needed.

## FastAPI Backend Changes

### What Stays

- `config.py` — config loader, unchanged
- `models.py` — Pydantic schemas, extended with new fields
- `DockerManager` — Docker SDK wrapper, mostly unchanged
- Test patterns and fixtures

### What Changes

**InstanceManager:**
- After setup, starts code-server as background process in container
- Tracks code-server status per instance
- `discover()` also checks/restarts code-server
- New method: `get_container_ip(container_name)` for proxy routing

**SessionStore:**
- Remove in-memory ring buffer (no more `max_output_bytes`, `append_output`)
- Session metadata only: id, type, status, exec_id, created_at
- Log file path derived from session_id: `/tmp/spine-sessions/{session_id}.log`

**SessionRelay (ws.py):**
- On PTY read, write output to log file inside container
- On WebSocket connect, stream full log file first, then switch to live
- Keep decoupled read loop that survives disconnects

**Static file serving removed** — Next.js handles all frontend.

### New Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/instances/{name}/vscode/status` | GET | Is code-server running? |
| `/api/instances/{name}/vscode/start` | POST | Start code-server if stopped |
| `/api/instances/{name}/sessions/{id}/kill` | POST | Kill session process (vs DELETE = remove metadata) |

### Updated Session Endpoints

- `DELETE /api/instances/{name}/sessions/{id}` — removes session metadata and cleans up log file
- `POST /api/instances/{name}/sessions/{id}/kill` — sends SIGTERM to process, marks as stopped, preserves log
- `GET /api/instances/{name}/sessions/{id}/output` — returns full log file contents (streamed)

### Model Changes

`SessionResponse` updated:
- `status` field values: `running`, `stopped`, `exited` (was: `running`, `done`, `error`)

`InstanceResponse` updated:
- Add `vscode_status` field: `running` | `stopped` | `starting`
- Add `container_ip` field for proxy routing

## Next.js Frontend

### Tech Stack

- Next.js 15+ with App Router
- TypeScript
- Tailwind CSS (dark theme matching current GitHub-dark aesthetic)
- xterm.js with FitAddon and WebGL addon (npm packages, not CDN)
- `http-proxy` for code-server reverse proxying

### Project Structure

```
frontend/
  app/
    layout.tsx              # Root layout, dark theme, global styles
    page.tsx                # Landing page — instance grid
    instances/
      [name]/
        page.tsx            # Instance detail — session list
        sessions/
          [id]/
            page.tsx        # Full-screen terminal
        vscode/
          page.tsx          # Full-screen VS Code iframe
  components/
    InstanceCard.tsx         # Instance card for grid
    CreateInstanceModal.tsx  # Repo picker + name form
    SessionList.tsx          # Session list with actions
    CreateSessionModal.tsx   # Session type picker
    TerminalView.tsx         # xterm.js wrapper with WebSocket
    VSCodeView.tsx           # code-server iframe wrapper
    Header.tsx               # Minimal page header with nav
    StatusBadge.tsx          # Running/stopped/exited indicator
    ConfirmDialog.tsx        # Reusable confirmation modal
  lib/
    api.ts                  # Typed fetch helpers for FastAPI endpoints
    types.ts                # TypeScript interfaces matching backend models
  next.config.ts            # Rewrites for /api/* and /ws/* proxy
  tailwind.config.ts
  package.json
  tsconfig.json
```

### Data Flow

- Server components fetch initial data from FastAPI on page load (SSR)
- Client components use `fetch()` for mutations (create, delete, kill)
- Polling (5-10s interval) for live status updates on landing and instance pages
- WebSocket for terminal I/O only

### Terminal Component

```typescript
// Simplified TerminalView flow
1. Mount: create Terminal instance with FitAddon
2. Fetch GET /api/instances/{name}/sessions/{id}/output
3. Write full history to terminal
4. Open WebSocket to /ws/instances/{name}/sessions/{id}
5. terminal.onData(data => ws.send(data))     // user input -> backend
6. ws.onmessage(event => terminal.write(data)) // backend output -> terminal
7. ResizeObserver -> fitAddon.fit() -> POST /resize
8. On disconnect: banner + exponential backoff retry
```

### Styling — Dark Mode Throughout

- Dark mode is the only mode — no light mode toggle, no system preference detection
- Tailwind CSS with `darkMode: 'class'` and `dark` class on `<html>` permanently
- Custom dark theme tokens matching current GitHub-dark palette:
  - Background: `#0d1117`, Surface: `#161b22`, Border: `#30363d`
  - Text: `#e6edf3`, Muted text: `#8b949e`, Accent: `#1f6feb`
- All components (modals, cards, forms, buttons, inputs, badges) styled dark
- xterm.js terminal uses matching dark theme (already dark by default)
- code-server uses its built-in dark theme (VS Code Dark+ is the default)
- Responsive layout — grid on landing, full viewport on terminal/vscode pages

## Docker Changes

### Dockerfile.base (updated)

Add code-server installation:

```dockerfile
# Existing: python, node, git, build tools, claude code
# New: code-server
RUN curl -fsSL https://code-server.dev/install.sh | sh
```

### Dockerfile.web (new — replaces current for Next.js)

```dockerfile
FROM node:22-slim
WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build
EXPOSE 3000
CMD ["npm", "start"]
```

### Dockerfile.api (renamed from current Dockerfile.web)

```dockerfile
FROM python:3.10-slim
WORKDIR /app
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ .
EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
```

### web.sh Updates

- Builds base image (unchanged)
- Runs updated docker-compose with `web` and `api` services
- Opens browser at `http://localhost:9000`
- Same flags: `--rebuild`, `--reset`

## Testing Strategy

### Backend (pytest)

- Update existing tests for refactored SessionStore (file-backed, no ring buffer)
- New tests for code-server lifecycle (start, status, restart on discover)
- New tests for session kill vs close vs delete semantics
- Update WebSocket tests for log-file-first-then-live-stream flow
- Keep all existing mocking patterns

### Frontend (Jest + React Testing Library)

- Component tests for InstanceCard, SessionList, CreateInstanceModal, etc.
- Terminal connection logic tested with mocked WebSocket
- No E2E tests — manual testing for a dev tool

### Integration

- `web.sh` as the smoke test
- Manual: create instance, open session, close browser, reopen, verify history
- Manual: open VS Code view, verify it loads and proxies correctly

## Migration Path

This is a rehaul, not an incremental migration. The work happens on a feature branch:

1. Create new `frontend/` directory with Next.js project
2. Refactor `backend/` — remove static file serving, update services
3. Update `docker/` — new Dockerfiles and compose
4. Update `Dockerfile.base` — add code-server
5. Update `web.sh` for new compose structure
6. Delete old `frontend/` vanilla JS files
7. Update tests
8. Update CLAUDE.md and README.md

The old vanilla JS frontend is fully replaced. No backward compatibility needed.
