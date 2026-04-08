# Spine Web

Web UI for remotely spinning up development containers with full claude access for any configured repo. Two-service architecture: Next.js frontend + FastAPI backend. Browser-based terminal access, VS Code (code-server) integration, and configurable session types.

Obviously built with claude.

## Quick Start

```bash
# 1. Set up environment
cp .env.sample .env   # fill in tokens
vim .env

# 2. One-command startup
./web.sh              # builds base image, starts services, opens browser at http://localhost:9000
```

Flags: `--rebuild` (force image rebuild), `--reset` (full teardown + rebuild)

### Manual steps

```bash
# Build base image first
docker build -f docker/Dockerfile.base -t spine-web-base:latest .

# Start both services
docker compose -f docker/docker-compose.yml up --build
# Opens at http://localhost:9000
```

## Features

### Instance Management

- Create named development containers from a config-driven repo registry
- Each instance gets a Docker container with the repo cloned, dependencies installed, and code-server pre-installed
- Containers persist across app restarts — discovered via Docker labels on startup
- Delete instances with full cleanup (stops container, removes relays, force-removes container)
- Instance names validated: 1-63 chars, alphanumeric with dots/hyphens/underscores, must start with alphanumeric
- Container naming: `spine-web-{display_name}-{uuid[:6]}` for uniqueness

### Browser-Based Terminal

- Full terminal emulation via xterm.js (JetBrains Mono font, GitHub dark theme)
- Real-time PTY bridge over WebSocket (`/ws/instances/{name}/sessions/{id}`)
- Session output persisted to log files inside the container (`/tmp/spine-sessions/{id}.log`) — reconnecting loads full history
- SessionRelay keeps reading PTY output in the background even when no browser tab is connected, so nothing is lost
- Terminal auto-resizes to fit the browser window (ResizeObserver + PTY resize API)
- Auto-reconnect on WebSocket disconnect (2-second retry interval)
- Binary data transfer for full terminal fidelity

### Session Lifecycle

- **Create**: pick a session type from the repo's config, optionally provide a prompt (for Claude sessions). Backend runs `docker exec` with a PTY
- **Monitor**: WebSocket streams PTY output in real-time; keyboard input sent back as binary
- **Resize**: frontend detects container resize and calls `POST /resize` with new cols/rows
- **Kill**: sets status to "stopped" — closing a browser tab does NOT terminate the process
- **Delete**: removes session from store, cleans up relay and socket
- **Auto-exit**: SessionRelay detects when the process ends and transitions status to "exited"
- Max 10 sessions per instance (returns 429 if exceeded)

### VS Code in Browser (code-server)

- Lazy-started: code-server launches on first visit to the VS Code page for an instance
- Runs inside the container on port 8080: `code-server --bind-addr 0.0.0.0:8080 --auth none --disable-telemetry {workdir}`
- Frontend polls status every 1 second for up to 30 seconds until ready
- Served in a full-screen iframe with clipboard read/write permissions
- All HTTP traffic reverse-proxied through Next.js route handler → FastAPI → container IP:8080

### Claude Code Integration

- Claude Code can be launched as a configurable session type (`command: ["claude", "--dangerously-skip-permissions"]`)
- UI detects "claude" in the command and shows an optional prompt textarea
- Prompt appended as `-p "{prompt}"` flag when provided
- Onboarding pre-seeded during container setup (`~/.claude.json` with `hasCompletedOnboarding: true, theme: dark`)
- Authentication via `CLAUDE_CODE_OAUTH_TOKEN` environment variable forwarded to containers

### Config-Driven Repo Registry

- `config.yaml` defines all available repos with clone URL, branch, workdir, session types, and setup commands
- Session types are per-repo — each repo can have different available sessions (bash, claude, python, etc.)
- Setup commands run after cloning (dependency installs, init scripts, etc.)
- Top-level `base_image` sets the Docker image for all containers

### Container Setup Pipeline

When an instance is created, the backend runs these steps asynchronously:

1. Configures Git credentials if `GITLAB_TOKEN` is set (`git config --global url.https://oauth2:{token}@gitlab.com/.insteadOf git@gitlab.com:`)
2. Clones the repo: `git clone --branch {branch} {url} {workdir}`
3. Runs each `setup_command` in sequence (wrapped in `bash -c`)
4. Pre-seeds Claude Code onboarding state

### Persistent Container Discovery

- All managed containers are tagged with Docker labels:
  - `spine-web.instance=true`
  - `spine-web.display_name={name}`
  - `spine-web.repo={repo_key}`
- On startup, `InstanceManager.discover()` finds all labeled containers and restores the in-memory registry
- Containers survive full app restarts without data loss

## Architecture

```
Browser (port 9000)
  -> Next.js (port 3000, exposed as 9000)
     -> Serves pages, proxies /api/* and /ws/* to FastAPI via middleware
     -> Proxies /vscode/{instance}/* to container's code-server via route handler
  -> FastAPI (port 8000, internal only)
     -> REST API for repos, instances, sessions, VS Code status
     -> WebSocket PTY bridge with file-backed logging
     -> Proxies VS Code HTTP to container IP:8080
  -> Docker Engine
     -> Dev containers with cloned repos, code-server, session processes
```

### Proxy Chain

- Next.js middleware intercepts `/api/*` and `/ws/*` requests at runtime, rewriting them to `API_URL` (default `http://api:8000`)
- VS Code traffic flows: browser iframe → Next.js route handler (`/vscode/[name]/[...path]/route.ts`) → FastAPI proxy endpoint → container's code-server on port 8080
- WebSocket connections for terminals go through Next.js middleware to FastAPI's WebSocket handler

### Docker Services (docker-compose.yml)

- **web**: Next.js app, port 9000:3000, env `API_URL=http://api:8000`
- **api**: FastAPI app, mounts Docker socket + config.yaml, reads `.env` for token forwarding

### Base Image (Dockerfile.base)

Dev container image with: Python 3.10, Node.js 22, code-server, Claude Code CLI, git, build-essential, vim. Non-root `dev` user (UID 1000). Workdir `/workspace`.

## API Reference

### Repositories


| Method | Path         | Description                                   |
| ------ | ------------ | --------------------------------------------- |
| GET    | `/api/repos` | List all repos from config with session types |


### Instances


| Method | Path                    | Description                                                      |
| ------ | ----------------------- | ---------------------------------------------------------------- |
| POST   | `/api/instances`        | Create instance (`{name, repo}`) — returns 201                   |
| GET    | `/api/instances`        | List all instances                                               |
| GET    | `/api/instances/{name}` | Get instance details (status, repo, vscode_status, container_ip) |
| DELETE | `/api/instances/{name}` | Stop and remove container — returns 204                          |


### Sessions


| Method | Path                                         | Description                                              |
| ------ | -------------------------------------------- | -------------------------------------------------------- |
| POST   | `/api/instances/{name}/sessions`             | Create session (`{session_type, prompt?}`) — returns 201 |
| GET    | `/api/instances/{name}/sessions`             | List all sessions for instance                           |
| GET    | `/api/instances/{name}/sessions/{id}`        | Get session details                                      |
| GET    | `/api/instances/{name}/sessions/{id}/output` | Get buffered terminal output from log file               |
| POST   | `/api/instances/{name}/sessions/{id}/kill`   | Mark session as stopped                                  |
| DELETE | `/api/instances/{name}/sessions/{id}`        | Delete session and clean up relay — returns 204          |
| POST   | `/api/instances/{name}/sessions/{id}/resize` | Resize PTY (`{cols, rows}`) — returns 204                |


### VS Code


| Method | Path                                        | Description                           |
| ------ | ------------------------------------------- | ------------------------------------- |
| GET    | `/api/instances/{name}/vscode/status`       | Check if code-server is running       |
| POST   | `/api/instances/{name}/vscode/start`        | Launch code-server in container       |
| ALL    | `/api/instances/{name}/vscode/proxy/{path}` | HTTP proxy to container's code-server |


### WebSocket


| Path                                 | Description                           |
| ------------------------------------ | ------------------------------------- |
| `/ws/instances/{name}/sessions/{id}` | Bidirectional PTY bridge — binary I/O |


## Configuration

Edit `config.yaml` to add/remove repos:

```yaml
base_image: spine-web-base:latest

repos:
  my-project:
    url: git@gitlab.com:org/my-project.git
    description: My project description
    branch: main
    workdir: /workspace/my-project          # default: /workspace/{repo-key}
    session_types:
      claude:
        command: ["claude", "--dangerously-skip-permissions"]
        description: Claude Code session
      bash:
        command: ["bash"]
        description: Shell session
    setup_commands:
      - "pip install -r requirements.txt"
```

### Environment Variables (.env)


| Variable                  | Purpose                                                                    |
| ------------------------- | -------------------------------------------------------------------------- |
| `CLAUDE_CODE_OAUTH_TOKEN` | Claude Code authentication token, forwarded to containers                  |
| `GITLAB_TOKEN`            | GitLab API token — used to configure `git config` HTTPS auth in containers |
| `GIT_USER_NAME`           | Git user name for commits inside containers                                |
| `GIT_USER_EMAIL`          | Git user email for commits inside containers                               |


## Project Structure

```
frontend/                  # Next.js 15 app (React 19, Tailwind CSS 4, TypeScript 5)
  app/
    layout.tsx             # Root layout, dark theme
    page.tsx               # Landing page — instance grid, auto-refresh 5s
    instances/
      [name]/
        page.tsx           # Instance detail — session list + VS Code link
        sessions/
          [id]/
            page.tsx       # Full-screen terminal (dynamically loaded, no SSR)
        vscode/
          page.tsx         # Full-screen VS Code iframe (polls until ready)
    vscode/
      [name]/
        [...path]/
          route.ts         # Server-side reverse proxy to code-server
  components/
    Header.tsx             # Nav header with optional back link and action buttons
    InstanceCard.tsx       # Card with name, status badge, repo, created date
    StatusBadge.tsx        # Colored badge (running/stopped/exited/starting/created)
    SessionList.tsx        # Session rows with open/kill/remove actions
    CreateInstanceModal.tsx  # Form: name input + repo dropdown
    CreateSessionModal.tsx   # Radio select session type + optional prompt textarea
    TerminalView.tsx       # xterm.js terminal with WebSocket, auto-resize, reconnect
    VSCodeView.tsx         # Polls status, starts code-server, renders iframe
    ConfirmDialog.tsx      # Reusable confirmation modal
  lib/
    api.ts                 # Typed fetch wrappers for all backend endpoints
    types.ts               # TypeScript interfaces (Repo, Instance, Session, etc.)
  middleware.ts            # Rewrites /api/* and /ws/* to API_URL at runtime
  next.config.mjs          # Minimal config (proxying handled by middleware)
backend/                   # FastAPI 0.115+ (Pydantic 2, Docker SDK 7, httpx 0.28)
  app/
    config.py              # YAML config loader with validation and caching
    models.py              # Pydantic request/response schemas
    main.py                # App factory — registers routes, discovers containers on init
    routes/
      instances.py         # REST endpoints for repos, instances, sessions, VS Code
      ws.py                # WebSocket handler + SessionRelay background reader
    services/
      instance_manager.py  # Container create/delete/discover, code-server, setup pipeline
      docker_manager.py    # Docker SDK wrapper (exec, resize, inspect, read_file, get IP)
      session_store.py     # In-memory session registry (max 10 per instance)
  tests/                   # pytest test suite
docker/
  Dockerfile.base          # Dev container: Python 3.10, Node 22, code-server, Claude CLI
  Dockerfile.web           # Next.js production build (Node 22 slim)
  Dockerfile.api           # FastAPI + uvicorn (Python 3.10 slim)
  docker-compose.yml       # Two services: web (port 9000) + api (internal)
config.yaml                # Repo registry (repos, session types, setup commands)
web.sh                     # One-command startup (--rebuild, --reset flags)
.env.sample                # Env vars forwarded to containers (tokens, git config)
```

## Development

```bash
# Install backend dependencies
cd backend
pip install -r requirements.txt

# Run tests
python -m pytest tests/ -v
```

## Key Design Decisions

- **Next.js + FastAPI** — React frontend with App Router, Python backend for Docker orchestration
- **Runtime API proxying** — middleware rewrites at runtime (not build-time) so `API_URL` can change per deployment
- **Dark mode throughout** — single dark theme, no light mode toggle
- **File-backed session logging** — output persisted to `/tmp/spine-sessions/{id}.log` inside each container, read back on reconnect
- **Session close vs kill** — closing a browser tab detaches the relay but does NOT terminate the process; explicit kill action needed
- **Lazy code-server** — not started on instance creation; launched on first VS Code page visit to save resources
- **Config-driven session types** — not hardcoded, defined per-repo in config.yaml
- **Persistent containers** — survive app restarts, discoverable by Docker labels
- **10 session limit per instance** — prevents resource exhaustion (returns HTTP 429)
- **Non-root dev containers** — processes run as `dev` user (UID 1000) for security

