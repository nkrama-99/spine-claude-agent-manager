# Spine Web Rehaul Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rehaul Spine Web from a vanilla JS + FastAPI monolith into a Next.js + FastAPI two-service architecture with file-backed session persistence, code-server integration, and proper page routing.

**Architecture:** Next.js (front door, port 3000) proxies API/WS/VS Code traffic to FastAPI (internal, port 8000) and dev containers. FastAPI manages Docker containers, sessions, and WebSocket PTY bridges. Dev containers run code-server on internal port 8080.

**Tech Stack:** Next.js 15 (App Router, TypeScript), Tailwind CSS, xterm.js, FastAPI, Docker SDK for Python, code-server, http-proxy

---

## File Map

### New Files

```
frontend/                          # Next.js project root
  package.json                     # Dependencies: next, react, tailwind, xterm, http-proxy
  tsconfig.json                    # TypeScript config
  next.config.ts                   # API/WS rewrites to FastAPI
  tailwind.config.ts               # Dark theme tokens
  app/
    globals.css                    # Tailwind directives + dark theme CSS vars
    layout.tsx                     # Root layout: dark class, font, metadata
    page.tsx                       # Landing page: instance grid
    instances/
      [name]/
        page.tsx                   # Instance detail: session list + VS Code
        sessions/
          [id]/
            page.tsx               # Full-screen terminal
        vscode/
          page.tsx                 # Full-screen VS Code iframe
  components/
    InstanceCard.tsx                # Card for instance grid
    CreateInstanceModal.tsx         # Modal: repo picker + name input
    SessionList.tsx                 # Session list with open/kill actions
    CreateSessionModal.tsx          # Modal: session type picker
    TerminalView.tsx                # xterm.js with WebSocket + history
    VSCodeView.tsx                  # code-server iframe wrapper
    Header.tsx                     # Minimal nav header
    StatusBadge.tsx                # Status pill (running/stopped/exited)
    ConfirmDialog.tsx              # Reusable confirm modal
  lib/
    api.ts                         # Typed fetch wrappers for all REST endpoints
    types.ts                       # TS interfaces matching backend Pydantic models
  proxy/
    vscode-proxy.ts                # http-proxy logic for code-server
docker/
  Dockerfile.api                   # FastAPI service (renamed from Dockerfile.web)
  Dockerfile.web                   # Next.js service (new)
```

### Modified Files

```
backend/app/models.py              # Add vscode_status, container_ip to InstanceResponse
backend/app/main.py                # Remove static file serving
backend/app/services/session_store.py  # Remove ring buffer, metadata only
backend/app/services/instance_manager.py  # Add code-server lifecycle, get_container_ip
backend/app/services/docker_manager.py   # Add exec_run_detached, exec_kill
backend/app/routes/instances.py    # Add kill/vscode endpoints, update output endpoint
backend/app/routes/ws.py           # File-backed logging in SessionRelay
backend/tests/conftest.py          # Update fixtures for new models
backend/tests/test_session_store.py     # Rewrite for metadata-only store
backend/tests/test_instance_manager.py  # Add code-server tests
backend/tests/test_instance_routes.py   # Add kill/vscode route tests
docker/Dockerfile.base             # Add code-server install
docker/docker-compose.yml          # Two services: web + api
web.sh                             # Update for two-service compose
```

### Deleted Files

```
frontend/index.html                # Replaced by Next.js
frontend/app.js                    # Replaced by Next.js
frontend/style.css                 # Replaced by Tailwind
frontend/node_modules/             # Will be replaced by Next.js node_modules
```

---

## Task 1: Create Feature Branch and Clean Old Frontend

**Files:**
- Delete: `frontend/index.html`, `frontend/app.js`, `frontend/style.css`

- [ ] **Step 1: Create feature branch**

```bash
git checkout -b feat/nextjs-rehaul
```

- [ ] **Step 2: Delete old vanilla JS frontend files**

```bash
rm frontend/index.html frontend/app.js frontend/style.css
rm -rf frontend/node_modules frontend/package-lock.json
```

Keep the `frontend/` directory — we'll scaffold Next.js into it.

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "chore: remove old vanilla JS frontend"
```

---

## Task 2: Refactor SessionStore to Metadata-Only

**Files:**
- Modify: `backend/app/services/session_store.py`
- Modify: `backend/tests/test_session_store.py`

- [ ] **Step 1: Write the failing tests**

Replace `backend/tests/test_session_store.py` entirely:

```python
import pytest


def test_create_session():
    from app.services.session_store import SessionStore
    store = SessionStore()
    session = store.create(session_type="claude", exec_id="exec-abc")
    assert session["type"] == "claude"
    assert session["status"] == "running"
    assert session["exec_id"] == "exec-abc"
    assert "id" in session
    assert "created_at" in session
    assert "output_buffer" not in session


def test_get_session():
    from app.services.session_store import SessionStore
    store = SessionStore()
    session = store.create(session_type="bash", exec_id="exec-xyz")
    fetched = store.get(session["id"])
    assert fetched is not None
    assert fetched["id"] == session["id"]


def test_get_missing_session():
    from app.services.session_store import SessionStore
    store = SessionStore()
    assert store.get("nonexistent") is None


def test_list_sessions():
    from app.services.session_store import SessionStore
    store = SessionStore()
    store.create(session_type="bash", exec_id="e1")
    store.create(session_type="claude", exec_id="e2")
    assert len(store.list_all()) == 2


def test_delete_session():
    from app.services.session_store import SessionStore
    store = SessionStore()
    session = store.create(session_type="bash", exec_id="e1")
    assert store.delete(session["id"]) is True
    assert store.get(session["id"]) is None


def test_delete_missing():
    from app.services.session_store import SessionStore
    store = SessionStore()
    assert store.delete("nonexistent") is False


def test_update_status():
    from app.services.session_store import SessionStore
    store = SessionStore()
    session = store.create(session_type="bash", exec_id="e1")
    store.update_status(session["id"], "stopped")
    assert store.get(session["id"])["status"] == "stopped"


def test_update_status_to_exited():
    from app.services.session_store import SessionStore
    store = SessionStore()
    session = store.create(session_type="bash", exec_id="e1")
    store.update_status(session["id"], "exited")
    assert store.get(session["id"])["status"] == "exited"


def test_max_sessions_exceeded():
    from app.services.session_store import SessionStore
    store = SessionStore(max_sessions=2)
    store.create(session_type="bash", exec_id="e1")
    store.create(session_type="bash", exec_id="e2")
    with pytest.raises(RuntimeError, match="Max sessions"):
        store.create(session_type="bash", exec_id="e3")


def test_count():
    from app.services.session_store import SessionStore
    store = SessionStore()
    assert store.count() == 0
    store.create(session_type="bash", exec_id="e1")
    assert store.count() == 1


def test_log_path():
    from app.services.session_store import SessionStore
    store = SessionStore()
    session = store.create(session_type="bash", exec_id="e1")
    assert store.get_log_path(session["id"]) == f"/tmp/spine-sessions/{session['id']}.log"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/test_session_store.py -v
```

Expected: `test_create_session` fails (output_buffer still present), `test_log_path` fails (method doesn't exist).

- [ ] **Step 3: Implement the refactored SessionStore**

Replace `backend/app/services/session_store.py`:

```python
import uuid
from datetime import datetime, timezone
from typing import Optional

LOG_DIR = "/tmp/spine-sessions"
MAX_SESSIONS = 10


class SessionStore:
    def __init__(self, max_sessions: int = MAX_SESSIONS):
        self._sessions: dict[str, dict] = {}
        self._max_sessions = max_sessions

    def create(self, session_type: str, exec_id: str) -> dict:
        if len(self._sessions) >= self._max_sessions:
            raise RuntimeError(f"Max sessions ({self._max_sessions}) exceeded")
        session_id = str(uuid.uuid4())[:8]
        session = {
            "id": session_id,
            "type": session_type,
            "status": "running",
            "exec_id": exec_id,
            "created_at": datetime.now(timezone.utc),
        }
        self._sessions[session_id] = session
        return session

    def get(self, session_id: str) -> Optional[dict]:
        return self._sessions.get(session_id)

    def list_all(self) -> list[dict]:
        return list(self._sessions.values())

    def delete(self, session_id: str) -> bool:
        return self._sessions.pop(session_id, None) is not None

    def update_status(self, session_id: str, status: str) -> None:
        session = self._sessions.get(session_id)
        if session:
            session["status"] = status

    def get_log_path(self, session_id: str) -> str:
        return f"{LOG_DIR}/{session_id}.log"

    def count(self) -> int:
        return len(self._sessions)
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd backend && python -m pytest tests/test_session_store.py -v
```

Expected: All 12 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/session_store.py backend/tests/test_session_store.py
git commit -m "refactor: strip SessionStore to metadata-only, add log_path"
```

---

## Task 3: Add exec_run_detached and exec_kill to DockerManager

**Files:**
- Modify: `backend/app/services/docker_manager.py`
- Modify: `backend/tests/test_docker_manager.py`

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_docker_manager.py`:

```python
def test_exec_run_detached(mock_docker_client):
    mock_docker_client.api.exec_create.return_value = {"Id": "exec-bg-1"}
    mock_docker_client.api.exec_start.return_value = None
    from app.services.docker_manager import DockerManager
    dm = DockerManager(client=mock_docker_client, container_name="test-container")
    exec_id = dm.exec_run_detached(cmd=["code-server", "--auth", "none"], workdir="/workspace")
    assert exec_id == "exec-bg-1"
    mock_docker_client.api.exec_create.assert_called_with(
        "test-container", cmd=["code-server", "--auth", "none"],
        tty=False, stdin=False, stdout=True, stderr=True,
        workdir="/workspace", detach=True,
    )


def test_exec_kill(mock_docker_client):
    container = mock_docker_client.containers.get.return_value
    from app.services.docker_manager import DockerManager
    dm = DockerManager(client=mock_docker_client, container_name="test-container")
    dm.exec_kill(pid=12345)
    container.exec_run.assert_called_once_with(cmd=["kill", "-TERM", "12345"])


def test_get_container_ip(mock_docker_client):
    container = mock_docker_client.containers.get.return_value
    container.attrs = {
        "NetworkSettings": {"Networks": {"bridge": {"IPAddress": "172.17.0.5"}}},
        "State": {"StartedAt": "2026-04-05T10:00:00Z"},
    }
    from app.services.docker_manager import DockerManager
    dm = DockerManager(client=mock_docker_client, container_name="test-container")
    assert dm.get_container_ip() == "172.17.0.5"


def test_get_container_ip_not_found(mock_docker_client):
    container = mock_docker_client.containers.get.return_value
    container.attrs = {"NetworkSettings": {"Networks": {}}, "State": {"StartedAt": "2026-04-05T10:00:00Z"}}
    from app.services.docker_manager import DockerManager
    dm = DockerManager(client=mock_docker_client, container_name="test-container")
    assert dm.get_container_ip() is None


def test_read_file_from_container(mock_docker_client):
    container = mock_docker_client.containers.get.return_value
    container.exec_run.return_value = (0, b"session output data")
    from app.services.docker_manager import DockerManager
    dm = DockerManager(client=mock_docker_client, container_name="test-container")
    data = dm.read_file("/tmp/spine-sessions/abc123.log")
    assert data == b"session output data"
    container.exec_run.assert_called_with(cmd=["cat", "/tmp/spine-sessions/abc123.log"])


def test_read_file_missing(mock_docker_client):
    container = mock_docker_client.containers.get.return_value
    container.exec_run.return_value = (1, b"cat: file not found")
    from app.services.docker_manager import DockerManager
    dm = DockerManager(client=mock_docker_client, container_name="test-container")
    data = dm.read_file("/tmp/spine-sessions/missing.log")
    assert data == b""
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/test_docker_manager.py -v
```

Expected: 6 new tests fail with `AttributeError`.

- [ ] **Step 3: Implement the new methods**

Replace `backend/app/services/docker_manager.py`:

```python
from typing import Optional

import docker
import docker.errors


class DockerManager:
    def __init__(self, client: Optional[docker.DockerClient] = None, container_name: str = ""):
        self._client = client or docker.from_env()
        self._container_name = container_name

    def get_container_status(self) -> dict:
        try:
            container = self._client.containers.get(self._container_name)
            return {"status": container.status, "name": self._container_name,
                    "uptime": container.attrs.get("State", {}).get("StartedAt")}
        except docker.errors.NotFound:
            return {"status": "not_found", "name": self._container_name}

    def start_container(self) -> None:
        self._client.containers.get(self._container_name).start()

    def stop_container(self) -> None:
        self._client.containers.get(self._container_name).stop()

    def exec_create_and_start(self, cmd: list[str], workdir: str = "/workspace") -> tuple[str, object]:
        exec_id = self._client.api.exec_create(
            self._container_name, cmd=cmd, tty=True, stdin=True, stdout=True, stderr=True, workdir=workdir,
        )["Id"]
        sock = self._client.api.exec_start(exec_id, tty=True, socket=True)
        return exec_id, sock

    def exec_run_detached(self, cmd: list[str], workdir: str = "/workspace") -> str:
        exec_id = self._client.api.exec_create(
            self._container_name, cmd=cmd, tty=False, stdin=False, stdout=True, stderr=True,
            workdir=workdir, detach=True,
        )["Id"]
        self._client.api.exec_start(exec_id, detach=True)
        return exec_id

    def exec_resize(self, exec_id: str, rows: int, cols: int) -> None:
        self._client.api.exec_resize(exec_id, height=rows, width=cols)

    def exec_inspect(self, exec_id: str) -> dict:
        return self._client.api.exec_inspect(exec_id)

    def exec_kill(self, pid: int) -> None:
        container = self._client.containers.get(self._container_name)
        container.exec_run(cmd=["kill", "-TERM", str(pid)])

    def get_container_ip(self) -> Optional[str]:
        try:
            container = self._client.containers.get(self._container_name)
            networks = container.attrs.get("NetworkSettings", {}).get("Networks", {})
            for net in networks.values():
                ip = net.get("IPAddress")
                if ip:
                    return ip
        except docker.errors.NotFound:
            pass
        return None

    def read_file(self, path: str) -> bytes:
        try:
            container = self._client.containers.get(self._container_name)
            exit_code, output = container.exec_run(cmd=["cat", path])
            if exit_code == 0:
                return output
        except docker.errors.NotFound:
            pass
        return b""
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd backend && python -m pytest tests/test_docker_manager.py -v
```

Expected: All 10 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/docker_manager.py backend/tests/test_docker_manager.py
git commit -m "feat: add exec_run_detached, exec_kill, get_container_ip, read_file to DockerManager"
```

---

## Task 4: Update Models for New Fields

**Files:**
- Modify: `backend/app/models.py`
- Modify: `backend/tests/test_models.py`

- [ ] **Step 1: Read current test_models.py**

Read `backend/tests/test_models.py` to understand existing tests.

- [ ] **Step 2: Write the failing tests**

Append to `backend/tests/test_models.py`:

```python
def test_instance_response_with_vscode():
    from app.models import InstanceResponse
    resp = InstanceResponse(
        name="myproject", container_name="spine-web-myproject-a1b2c3",
        status="running", repo="core-utils", vscode_status="running",
        container_ip="172.17.0.5",
    )
    assert resp.vscode_status == "running"
    assert resp.container_ip == "172.17.0.5"


def test_instance_response_defaults():
    from app.models import InstanceResponse
    resp = InstanceResponse(
        name="myproject", container_name="spine-web-myproject-a1b2c3",
        status="running", repo="core-utils",
    )
    assert resp.vscode_status is None
    assert resp.container_ip is None
```

- [ ] **Step 3: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/test_models.py -v -k "vscode"
```

Expected: FAIL — `vscode_status` field doesn't exist.

- [ ] **Step 4: Update models.py**

In `backend/app/models.py`, update `InstanceResponse`:

```python
class InstanceResponse(BaseModel):
    name: str
    container_name: str
    status: str
    repo: str
    created_at: Optional[str] = None
    vscode_status: Optional[str] = None
    container_ip: Optional[str] = None
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
cd backend && python -m pytest tests/test_models.py -v
```

Expected: All tests PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/models.py backend/tests/test_models.py
git commit -m "feat: add vscode_status and container_ip to InstanceResponse"
```

---

## Task 5: Add Code-Server Lifecycle to InstanceManager

**Files:**
- Modify: `backend/app/services/instance_manager.py`
- Modify: `backend/tests/test_instance_manager.py`

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_instance_manager.py`:

```python
def test_start_code_server(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    instance = mgr.create_instance("myproject", "core-utils")
    container_name = instance["container_name"]
    container = mock_docker_client.containers.get.return_value
    container.exec_run.return_value = (0, b"")
    mgr.start_code_server(container_name)
    # Verify code-server was started
    assert mgr._registry[container_name]["vscode_exec_id"] is not None


def test_get_vscode_status_running(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    instance = mgr.create_instance("myproject", "core-utils")
    container_name = instance["container_name"]
    container = mock_docker_client.containers.get.return_value
    container.exec_run.return_value = (0, b"")
    mgr.start_code_server(container_name)
    mock_docker_client.api.exec_inspect.return_value = {"Running": True}
    assert mgr.get_vscode_status(container_name) == "running"


def test_get_vscode_status_not_started(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    instance = mgr.create_instance("myproject", "core-utils")
    assert mgr.get_vscode_status(instance["container_name"]) == "stopped"


def test_get_container_ip(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    container = mock_docker_client.containers.get.return_value
    container.attrs = {
        "NetworkSettings": {"Networks": {"bridge": {"IPAddress": "172.17.0.5"}}},
        "State": {"StartedAt": "2026-04-05T10:00:00Z"},
    }
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    instance = mgr.create_instance("myproject", "core-utils")
    ip = mgr.get_container_ip(instance["container_name"])
    assert ip == "172.17.0.5"


def test_to_response_includes_vscode(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    instance = mgr.create_instance("myproject", "core-utils")
    assert "vscode_status" in instance
    assert "container_ip" in instance
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/test_instance_manager.py -v -k "code_server or vscode or container_ip"
```

Expected: All 5 new tests FAIL.

- [ ] **Step 3: Implement code-server lifecycle in InstanceManager**

Update `backend/app/services/instance_manager.py`. Add these methods and modify `_to_response`:

After the existing imports, add no new imports. Modify the class:

1. In `create_instance`, add `"vscode_exec_id": None` to the registry entry.
2. In `discover`, add `"vscode_exec_id": None` to the registry entry.
3. Add `start_code_server` method:

```python
def start_code_server(self, container_name: str) -> None:
    entry = self._registry.get(container_name)
    if not entry:
        return
    repo_key = entry["repo"]
    repo_config = self._config.get("repos", {}).get(repo_key, {})
    workdir = repo_config.get("workdir", f"/workspace/{repo_key}")
    dm = entry["docker_manager"]
    exec_id = dm.exec_run_detached(
        cmd=["code-server", "--bind-addr", "0.0.0.0:8080",
             "--auth", "none", "--disable-telemetry", workdir],
        workdir=workdir,
    )
    entry["vscode_exec_id"] = exec_id
```

4. Add `get_vscode_status` method:

```python
def get_vscode_status(self, container_name: str) -> str:
    entry = self._registry.get(container_name)
    if not entry or not entry.get("vscode_exec_id"):
        return "stopped"
    try:
        dm = entry["docker_manager"]
        info = dm.exec_inspect(entry["vscode_exec_id"])
        return "running" if info.get("Running") else "stopped"
    except Exception:
        return "stopped"
```

5. Add `get_container_ip` method:

```python
def get_container_ip(self, container_name: str) -> str | None:
    entry = self._registry.get(container_name)
    if not entry:
        return None
    dm = entry["docker_manager"]
    return dm.get_container_ip()
```

6. Update `_to_response` to include new fields:

```python
def _to_response(self, container_name: str) -> dict:
    entry = self._registry[container_name]
    container = entry.get("_container")
    if container is not None:
        try:
            container.reload()
        except Exception:
            pass
        status = container.status
    else:
        try:
            container = self._client.containers.get(container_name)
            status = container.status
        except docker.errors.NotFound:
            status = "not_found"
    return {
        "display_name": entry["display_name"], "container_name": container_name,
        "repo": entry["repo"], "status": status, "created_at": entry["created_at"],
        "vscode_status": self.get_vscode_status(container_name),
        "container_ip": self.get_container_ip(container_name),
    }
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd backend && python -m pytest tests/test_instance_manager.py -v
```

Expected: All tests PASS (existing + 5 new).

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/instance_manager.py backend/tests/test_instance_manager.py
git commit -m "feat: add code-server lifecycle and container IP to InstanceManager"
```

---

## Task 6: Update Routes — Kill Session, VS Code Endpoints, File-Backed Output

**Files:**
- Modify: `backend/app/routes/instances.py`
- Modify: `backend/tests/test_instance_routes.py`

- [ ] **Step 1: Write the failing tests**

Append to `backend/tests/test_instance_routes.py`:

```python
def test_kill_session(client, mock_instance_manager):
    create_resp = client.post(f"/api/instances/{INST}/sessions", json={"session_type": "bash"})
    session_id = create_resp.json()["id"]
    resp = client.post(f"/api/instances/{INST}/sessions/{session_id}/kill")
    assert resp.status_code == 200
    # Session should still exist but with stopped status
    get_resp = client.get(f"/api/instances/{INST}/sessions/{session_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["status"] == "stopped"


def test_kill_session_not_found(client, mock_instance_manager):
    resp = client.post(f"/api/instances/{INST}/sessions/nonexistent/kill")
    assert resp.status_code == 404


def test_vscode_status(client, mock_instance_manager):
    mock_instance_manager.get_vscode_status.return_value = "running"
    resp = client.get(f"/api/instances/{INST}/vscode/status")
    assert resp.status_code == 200
    assert resp.json()["running"] is True


def test_vscode_start(client, mock_instance_manager):
    resp = client.post(f"/api/instances/{INST}/vscode/start")
    assert resp.status_code == 200
    mock_instance_manager.start_code_server.assert_called_once_with(INST)


def test_get_session_output_file_backed(client, mock_instance_manager):
    create_resp = client.post(f"/api/instances/{INST}/sessions", json={"session_type": "bash"})
    session_id = create_resp.json()["id"]
    dm = mock_instance_manager.get_docker_manager.return_value
    dm.read_file.return_value = b"file backed output"
    resp = client.get(f"/api/instances/{INST}/sessions/{session_id}/output")
    assert resp.status_code == 200
    assert resp.json()["output"] == "file backed output"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/test_instance_routes.py -v -k "kill or vscode or file_backed"
```

Expected: All 5 new tests FAIL.

- [ ] **Step 3: Update instances.py**

Add kill endpoint after the existing delete session endpoint:

```python
@router.post("/api/instances/{name}/sessions/{session_id}/kill")
def kill_session(name: str, session_id: str):
    _require_instance(name)
    ss = _instance_manager.get_session_store(name)
    session = ss.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    ss.update_status(session_id, "stopped")
    return {"status": "stopped"}
```

Add VS Code endpoints:

```python
@router.get("/api/instances/{name}/vscode/status")
def vscode_status(name: str):
    _require_instance(name)
    status = _instance_manager.get_vscode_status(name)
    return {"running": status == "running", "status": status}


@router.post("/api/instances/{name}/vscode/start")
def vscode_start(name: str):
    _require_instance(name)
    _instance_manager.start_code_server(name)
    return {"status": "starting"}
```

Update the `get_session_output` endpoint to use file-backed reading:

```python
@router.get("/api/instances/{name}/sessions/{session_id}/output", response_model=SessionOutput)
def get_session_output(name: str, session_id: str):
    _require_instance(name)
    ss = _instance_manager.get_session_store(name)
    session = ss.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    dm = _instance_manager.get_docker_manager(name)
    log_path = ss.get_log_path(session_id)
    data = dm.read_file(log_path)
    return SessionOutput(output=data.decode("utf-8", errors="replace"))
```

- [ ] **Step 4: Run all route tests**

```bash
cd backend && python -m pytest tests/test_instance_routes.py -v
```

Expected: All tests PASS. Note: the old `test_get_session_output` test needs updating — it used `ss.append_output` which no longer exists. Update it:

```python
def test_get_session_output(client, mock_instance_manager):
    create_resp = client.post(f"/api/instances/{INST}/sessions", json={"session_type": "bash"})
    session_id = create_resp.json()["id"]
    dm = mock_instance_manager.get_docker_manager.return_value
    dm.read_file.return_value = b"hello world"
    resp = client.get(f"/api/instances/{INST}/sessions/{session_id}/output")
    assert resp.status_code == 200
    assert resp.json()["output"] == "hello world"
```

- [ ] **Step 5: Run full backend test suite**

```bash
cd backend && python -m pytest tests/ -v
```

Expected: All tests PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/app/routes/instances.py backend/tests/test_instance_routes.py
git commit -m "feat: add kill session, vscode status/start endpoints, file-backed output"
```

---

## Task 7: Update SessionRelay for File-Backed Logging

**Files:**
- Modify: `backend/app/routes/ws.py`

- [ ] **Step 1: Update SessionRelay**

Replace the `SessionRelay` class and `_bridge` function in `backend/app/routes/ws.py`:

```python
import asyncio
import os
from typing import Optional
import docker.errors
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter(tags=["websocket"])
_instance_manager = None
_relays: dict[tuple[str, str], "SessionRelay"] = {}


def init(instance_manager):
    global _instance_manager
    _instance_manager = instance_manager


def _get_socket_for_session(instance_name: str, session_id: str):
    from app.routes.instances import _sockets
    return _sockets.get((instance_name, session_id))


class SessionRelay:
    """Reads PTY output, writes to log file inside container, forwards to WebSocket."""

    def __init__(self, sock, session_store, docker_manager, instance_name, session_id):
        self._sock = sock
        self._ss = session_store
        self._dm = docker_manager
        self._instance_name = instance_name
        self._session_id = session_id
        self._active_ws: Optional[WebSocket] = None
        self._reader_task: Optional[asyncio.Task] = None
        self.alive = True
        self._log_path = session_store.get_log_path(session_id)

    def start(self):
        self._ensure_log_dir()
        self._reader_task = asyncio.create_task(self._read_loop())

    def _ensure_log_dir(self):
        """Create the session log directory inside the container."""
        try:
            container = self._dm._client.containers.get(self._dm._container_name)
            container.exec_run(cmd=["mkdir", "-p", "/tmp/spine-sessions"], user="root")
        except Exception:
            pass

    async def _read_loop(self):
        loop = asyncio.get_running_loop()
        try:
            while True:
                data = await loop.run_in_executor(None, self._sock.read, 4096)
                if not data:
                    break
                # Write to log file inside container
                await loop.run_in_executor(None, self._write_to_log, data)
                # Forward to active WebSocket
                ws = self._active_ws
                if ws is not None:
                    try:
                        await ws.send_bytes(data)
                    except Exception:
                        self._active_ws = None
        except (OSError, asyncio.CancelledError):
            pass
        finally:
            self.alive = False
            try:
                self._sock.close()
            except OSError:
                pass
            try:
                dm = _instance_manager.get_docker_manager(self._instance_name)
                session = self._ss.get(self._session_id)
                if session:
                    info = dm.exec_inspect(session["exec_id"])
                    if not info["Running"]:
                        self._ss.update_status(self._session_id, "exited")
            except Exception:
                self._ss.update_status(self._session_id, "exited")
            _relays.pop((self._instance_name, self._session_id), None)

    def _write_to_log(self, data: bytes):
        """Append data to the session log file inside the container."""
        try:
            container = self._dm._client.containers.get(self._dm._container_name)
            # Use exec_run with sh -c to append binary data to log file
            import base64
            b64 = base64.b64encode(data).decode()
            container.exec_run(
                cmd=["sh", "-c", f"echo -n '{b64}' | base64 -d >> {self._log_path}"],
                user="root",
            )
        except Exception:
            pass

    async def attach(self, ws: WebSocket):
        self._active_ws = ws

    def detach(self):
        self._active_ws = None

    @property
    def write_fd(self):
        return self._sock._sock.fileno()


def cleanup_relays_for_instance(instance_name: str):
    keys = [k for k in _relays if k[0] == instance_name]
    for key in keys:
        _relays.pop(key, None)


def cleanup_relay(instance_name: str, session_id: str):
    _relays.pop((instance_name, session_id), None)


async def _bridge(websocket: WebSocket, instance_name: str, session_id: str):
    instance = _instance_manager.get_instance(instance_name)
    if instance is None:
        await websocket.accept()
        await websocket.close(code=4004, reason="Instance not found")
        return
    ss = _instance_manager.get_session_store(instance_name)
    dm = _instance_manager.get_docker_manager(instance_name)
    session = ss.get(session_id)
    if session is None:
        await websocket.accept()
        await websocket.close(code=4004, reason="Session not found")
        return
    key = (instance_name, session_id)
    relay = _relays.get(key)
    if relay is None or not relay.alive:
        sock = _get_socket_for_session(instance_name, session_id)
        if sock is None:
            await websocket.accept()
            await websocket.close(code=4004, reason="No socket for session")
            return
        relay = SessionRelay(sock, ss, dm, instance_name, session_id)
        relay.start()
        _relays[key] = relay
    await websocket.accept()
    # Send full log history first
    log_path = ss.get_log_path(session_id)
    log_data = dm.read_file(log_path)
    if log_data:
        await websocket.send_bytes(log_data)
    await relay.attach(websocket)
    loop = asyncio.get_running_loop()
    try:
        while True:
            data = await websocket.receive_bytes()
            await loop.run_in_executor(None, os.write, relay.write_fd, data)
    except (WebSocketDisconnect, OSError):
        pass
    finally:
        relay.detach()


@router.websocket("/ws/instances/{name}/sessions/{session_id}")
async def ws_session(websocket: WebSocket, name: str, session_id: str):
    await _bridge(websocket, name, session_id)
```

- [ ] **Step 2: Run WebSocket tests**

```bash
cd backend && python -m pytest tests/test_ws_routes.py -v
```

Expected: PASS (existing test still works).

- [ ] **Step 3: Run full backend test suite**

```bash
cd backend && python -m pytest tests/ -v
```

Expected: All tests PASS.

- [ ] **Step 4: Commit**

```bash
git add backend/app/routes/ws.py
git commit -m "feat: file-backed session logging in SessionRelay"
```

---

## Task 8: Update main.py — Remove Static File Serving

**Files:**
- Modify: `backend/app/main.py`

- [ ] **Step 1: Update main.py**

Replace `backend/app/main.py`:

```python
from fastapi import FastAPI
from app.config import get_config
from app.routes import instances, ws
from app.services.instance_manager import InstanceManager


def create_app(instance_manager=None, config=None) -> FastAPI:
    app = FastAPI(title="Spine Web API", version="2.0.0")
    if config is None:
        config = get_config()
    if instance_manager is None:
        instance_manager = InstanceManager(config=config)
        instance_manager.discover()
    instances.init(instance_manager, config)
    ws.init(instance_manager)
    app.include_router(instances.router)
    app.include_router(ws.router)
    return app
```

- [ ] **Step 2: Run full backend test suite**

```bash
cd backend && python -m pytest tests/ -v
```

Expected: All tests PASS.

- [ ] **Step 3: Commit**

```bash
git add backend/app/main.py
git commit -m "refactor: remove static file serving from FastAPI, API-only now"
```

---

## Task 9: Update conftest.py for New Model Fields

**Files:**
- Modify: `backend/tests/conftest.py`

- [ ] **Step 1: Update fixtures**

Update `backend/tests/conftest.py` — add `vscode_status` and `container_ip` to the mock return values, and add mock methods:

```python
import pytest
from unittest.mock import MagicMock
from fastapi.testclient import TestClient


@pytest.fixture
def sample_config():
    return {
        "base_image": "test-base:latest",
        "repos": {
            "core-utils": {
                "url": "git@gitlab.com:group/core-utils.git",
                "description": "Shared utils",
                "branch": "dev",
                "workdir": "/workspace/core-utils",
                "session_types": {
                    "claude": {"command": ["claude", "--dangerously-skip-permissions"], "description": "Claude session"},
                    "bash": {"command": ["bash"], "description": "Shell"},
                },
                "setup_commands": [],
            },
        },
    }


@pytest.fixture
def mock_instance_manager(sample_config):
    mgr = MagicMock()
    mgr.config = sample_config
    mgr.create_instance.return_value = {
        "display_name": "myproject", "container_name": "spine-web-myproject-a1b2c3",
        "repo": "core-utils", "status": "running", "created_at": "2026-04-05T10:00:00Z",
        "vscode_status": "stopped", "container_ip": "172.17.0.5",
    }
    mgr.list_instances.return_value = [{
        "display_name": "myproject", "container_name": "spine-web-myproject-a1b2c3",
        "repo": "core-utils", "status": "running", "created_at": "2026-04-05T10:00:00Z",
        "vscode_status": "stopped", "container_ip": "172.17.0.5",
    }]
    mgr.get_instance.return_value = {
        "display_name": "myproject", "container_name": "spine-web-myproject-a1b2c3",
        "repo": "core-utils", "status": "running", "created_at": "2026-04-05T10:00:00Z",
        "vscode_status": "stopped", "container_ip": "172.17.0.5",
    }
    mgr.get_repo_key.return_value = "core-utils"
    mgr.get_vscode_status.return_value = "stopped"
    mgr.get_container_ip.return_value = "172.17.0.5"
    mock_dm = MagicMock()
    mock_dm.exec_create_and_start.return_value = ("exec-1", MagicMock())
    mock_dm.exec_inspect.return_value = {"Running": True, "ExitCode": 0}
    mock_dm.read_file.return_value = b""
    mgr.get_docker_manager.return_value = mock_dm
    from app.services.session_store import SessionStore
    mock_ss = SessionStore()
    mgr.get_session_store.return_value = mock_ss
    return mgr


@pytest.fixture
def app(mock_instance_manager, sample_config):
    from app.main import create_app
    return create_app(instance_manager=mock_instance_manager, config=sample_config)


@pytest.fixture
def client(app):
    return TestClient(app)
```

- [ ] **Step 2: Run full test suite**

```bash
cd backend && python -m pytest tests/ -v
```

Expected: All tests PASS.

- [ ] **Step 3: Commit**

```bash
git add backend/tests/conftest.py
git commit -m "test: update conftest fixtures for vscode and container_ip fields"
```

---

## Task 10: Update Docker — Base Image, API Dockerfile, Compose

**Files:**
- Modify: `docker/Dockerfile.base`
- Modify: `docker/Dockerfile.web` → rename to `docker/Dockerfile.api`
- Modify: `docker/docker-compose.yml`

- [ ] **Step 1: Update Dockerfile.base to install code-server**

Add code-server installation before the `USER dev` line in `docker/Dockerfile.base`. Insert after the `RUN useradd...` block and before `ENV DISABLE_AUTOUPDATER=1`:

```dockerfile
# code-server (VS Code in browser)
RUN curl -fsSL https://code-server.dev/install.sh | sh
```

- [ ] **Step 2: Create Dockerfile.api (rename + update current Dockerfile.web)**

Rename `docker/Dockerfile.web` to `docker/Dockerfile.api` and update its contents:

```bash
mv docker/Dockerfile.web docker/Dockerfile.api
```

Replace `docker/Dockerfile.api`:

```dockerfile
# Spine Web API — FastAPI backend for managing dev containers
FROM python:3.10-slim

RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app

EXPOSE 8000

CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 3: Update docker-compose.yml**

Replace `docker/docker-compose.yml`:

```yaml
services:
  web:
    build:
      context: ..
      dockerfile: docker/Dockerfile.web
    container_name: spine-web
    ports:
      - "9000:3000"
    environment:
      - API_URL=http://api:8000
    depends_on:
      - api
    restart: unless-stopped

  api:
    build:
      context: ..
      dockerfile: docker/Dockerfile.api
    container_name: spine-api
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
      - ../config.yaml:/app/config.yaml:ro
    environment:
      - CONFIG_PATH=/app/config.yaml
    env_file:
      - path: ../.env
        required: false
    restart: unless-stopped
```

- [ ] **Step 4: Commit**

```bash
git add docker/Dockerfile.base docker/Dockerfile.api docker/docker-compose.yml
git rm docker/Dockerfile.web 2>/dev/null || true
git add -A docker/
git commit -m "feat: split Docker into api + web services, add code-server to base image"
```

---

## Task 11: Scaffold Next.js Project

**Files:**
- Create: `frontend/package.json`, `frontend/tsconfig.json`, `frontend/next.config.ts`, `frontend/tailwind.config.ts`, `frontend/postcss.config.js`, `frontend/app/globals.css`, `frontend/app/layout.tsx`

- [ ] **Step 1: Initialize Next.js project**

```bash
cd frontend
npx create-next-app@latest . --typescript --tailwind --eslint --app --src-dir=false --import-alias="@/*" --use-npm --no-turbopack
```

If the directory isn't empty, clear it first or use `--yes`. If `create-next-app` doesn't work in this context, manually create the files.

- [ ] **Step 2: Install additional dependencies**

```bash
cd frontend
npm install @xterm/xterm @xterm/addon-fit @xterm/addon-webgl http-proxy
npm install -D @types/http-proxy
```

- [ ] **Step 3: Configure next.config.ts with API rewrites**

Replace `frontend/next.config.ts`:

```typescript
import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  async rewrites() {
    const apiUrl = process.env.API_URL || "http://localhost:8000";
    return [
      {
        source: "/api/:path*",
        destination: `${apiUrl}/api/:path*`,
      },
    ];
  },
  // WebSocket proxying is handled separately via custom middleware
};

export default nextConfig;
```

- [ ] **Step 4: Configure Tailwind with dark theme tokens**

Replace `frontend/tailwind.config.ts`:

```typescript
import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx}",
    "./components/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        spine: {
          bg: "#0d1117",
          surface: "#161b22",
          border: "#30363d",
          text: "#e6edf3",
          muted: "#8b949e",
          accent: "#1f6feb",
          "accent-hover": "#388bfd",
          danger: "#f85149",
          success: "#3fb950",
          warning: "#d29922",
        },
      },
    },
  },
  plugins: [],
};

export default config;
```

- [ ] **Step 5: Set up globals.css**

Replace `frontend/app/globals.css`:

```css
@tailwind base;
@tailwind components;
@tailwind utilities;

:root {
  --bg: #0d1117;
  --surface: #161b22;
  --border: #30363d;
  --text: #e6edf3;
  --muted: #8b949e;
  --accent: #1f6feb;
}

body {
  background-color: var(--bg);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Oxygen, Ubuntu, sans-serif;
}

/* xterm.js container */
.xterm-container {
  width: 100%;
  height: 100%;
}

.xterm-container .xterm {
  height: 100%;
}
```

- [ ] **Step 6: Set up root layout**

Replace `frontend/app/layout.tsx`:

```tsx
import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Spine",
  description: "Development container management",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <body className="bg-spine-bg text-spine-text min-h-screen">
        {children}
      </body>
    </html>
  );
}
```

- [ ] **Step 7: Verify Next.js builds**

```bash
cd frontend && npm run build
```

Expected: Build succeeds.

- [ ] **Step 8: Commit**

```bash
git add frontend/
git commit -m "feat: scaffold Next.js project with Tailwind dark theme"
```

---

## Task 12: TypeScript Types and API Client

**Files:**
- Create: `frontend/lib/types.ts`
- Create: `frontend/lib/api.ts`

- [ ] **Step 1: Create types.ts**

Create `frontend/lib/types.ts`:

```typescript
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
```

- [ ] **Step 2: Create api.ts**

Create `frontend/lib/api.ts`:

```typescript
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
```

- [ ] **Step 3: Verify it compiles**

```bash
cd frontend && npx tsc --noEmit
```

Expected: No type errors.

- [ ] **Step 4: Commit**

```bash
git add frontend/lib/
git commit -m "feat: add TypeScript types and API client for all backend endpoints"
```

---

## Task 13: Shared UI Components

**Files:**
- Create: `frontend/components/StatusBadge.tsx`
- Create: `frontend/components/Header.tsx`
- Create: `frontend/components/ConfirmDialog.tsx`

- [ ] **Step 1: Create StatusBadge**

Create `frontend/components/StatusBadge.tsx`:

```tsx
"use client";

const STATUS_STYLES: Record<string, string> = {
  running: "bg-spine-success/20 text-spine-success",
  stopped: "bg-spine-danger/20 text-spine-danger",
  exited: "bg-spine-muted/20 text-spine-muted",
  starting: "bg-spine-warning/20 text-spine-warning",
  created: "bg-spine-accent/20 text-spine-accent",
};

export default function StatusBadge({ status }: { status: string }) {
  const style = STATUS_STYLES[status] || STATUS_STYLES.exited;
  return (
    <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium ${style}`}>
      <span className="w-1.5 h-1.5 rounded-full bg-current" />
      {status}
    </span>
  );
}
```

- [ ] **Step 2: Create Header**

Create `frontend/components/Header.tsx`:

```tsx
import Link from "next/link";

interface HeaderProps {
  title: string;
  backHref?: string;
  backLabel?: string;
  actions?: React.ReactNode;
}

export default function Header({ title, backHref, backLabel, actions }: HeaderProps) {
  return (
    <header className="flex items-center justify-between px-4 py-3 bg-spine-surface border-b border-spine-border">
      <div className="flex items-center gap-3">
        {backHref && (
          <Link
            href={backHref}
            className="text-spine-muted hover:text-spine-text text-sm"
          >
            &larr; {backLabel || "Back"}
          </Link>
        )}
        <h1 className="text-lg font-semibold text-spine-text">{title}</h1>
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </header>
  );
}
```

- [ ] **Step 3: Create ConfirmDialog**

Create `frontend/components/ConfirmDialog.tsx`:

```tsx
"use client";

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  message: string;
  confirmLabel?: string;
  onConfirm: () => void;
  onCancel: () => void;
}

export default function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = "Confirm",
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-spine-surface border border-spine-border rounded-lg p-6 max-w-md w-full mx-4">
        <h2 className="text-lg font-semibold text-spine-text mb-2">{title}</h2>
        <p className="text-spine-muted text-sm mb-6">{message}</p>
        <div className="flex justify-end gap-3">
          <button
            onClick={onCancel}
            className="px-4 py-2 text-sm rounded-md border border-spine-border text-spine-text hover:bg-spine-border/50"
          >
            Cancel
          </button>
          <button
            onClick={onConfirm}
            className="px-4 py-2 text-sm rounded-md bg-spine-danger text-white hover:bg-spine-danger/80"
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Verify it compiles**

```bash
cd frontend && npx tsc --noEmit
```

Expected: No type errors.

- [ ] **Step 5: Commit**

```bash
git add frontend/components/StatusBadge.tsx frontend/components/Header.tsx frontend/components/ConfirmDialog.tsx
git commit -m "feat: add shared UI components — StatusBadge, Header, ConfirmDialog"
```

---

## Task 14: Landing Page — Instance Grid

**Files:**
- Create: `frontend/components/InstanceCard.tsx`
- Create: `frontend/components/CreateInstanceModal.tsx`
- Modify: `frontend/app/page.tsx`

- [ ] **Step 1: Create InstanceCard**

Create `frontend/components/InstanceCard.tsx`:

```tsx
"use client";

import Link from "next/link";
import StatusBadge from "./StatusBadge";
import type { Instance } from "@/lib/types";

interface InstanceCardProps {
  instance: Instance;
  onDelete: (containerName: string) => void;
}

export default function InstanceCard({ instance, onDelete }: InstanceCardProps) {
  return (
    <div className="bg-spine-surface border border-spine-border rounded-lg p-4 hover:border-spine-accent/50 transition-colors">
      <div className="flex items-start justify-between mb-3">
        <Link
          href={`/instances/${encodeURIComponent(instance.container_name)}`}
          className="text-spine-text font-medium hover:text-spine-accent"
        >
          {instance.name}
        </Link>
        <StatusBadge status={instance.status} />
      </div>
      <div className="text-spine-muted text-sm mb-3">
        <span className="inline-block bg-spine-border/50 px-2 py-0.5 rounded text-xs">
          {instance.repo}
        </span>
      </div>
      {instance.created_at && (
        <p className="text-spine-muted text-xs mb-3">
          Created {new Date(instance.created_at).toLocaleDateString()}
        </p>
      )}
      <div className="flex justify-between items-center">
        <Link
          href={`/instances/${encodeURIComponent(instance.container_name)}`}
          className="text-spine-accent text-sm hover:text-spine-accent-hover"
        >
          Open &rarr;
        </Link>
        <button
          onClick={(e) => {
            e.preventDefault();
            onDelete(instance.container_name);
          }}
          className="text-spine-muted text-xs hover:text-spine-danger"
        >
          Delete
        </button>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Create CreateInstanceModal**

Create `frontend/components/CreateInstanceModal.tsx`:

```tsx
"use client";

import { useState } from "react";
import type { Repo } from "@/lib/types";

interface CreateInstanceModalProps {
  open: boolean;
  repos: Repo[];
  onClose: () => void;
  onCreate: (name: string, repo: string) => void;
}

export default function CreateInstanceModal({
  open,
  repos,
  onClose,
  onCreate,
}: CreateInstanceModalProps) {
  const [name, setName] = useState("");
  const [repo, setRepo] = useState(repos[0]?.key || "");
  const [error, setError] = useState("");

  if (!open) return null;

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError("Name is required");
      return;
    }
    if (!/^[a-zA-Z0-9][a-zA-Z0-9._-]*$/.test(name)) {
      setError("Name must start with alphanumeric, then alphanumeric, dots, dashes, or underscores");
      return;
    }
    setError("");
    onCreate(name, repo);
    setName("");
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-spine-surface border border-spine-border rounded-lg p-6 max-w-md w-full mx-4">
        <h2 className="text-lg font-semibold text-spine-text mb-4">New Instance</h2>
        <form onSubmit={handleSubmit}>
          <div className="mb-4">
            <label className="block text-sm text-spine-muted mb-1">Name</label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full px-3 py-2 bg-spine-bg border border-spine-border rounded-md text-spine-text text-sm focus:outline-none focus:border-spine-accent"
              placeholder="my-project"
              autoFocus
            />
          </div>
          <div className="mb-4">
            <label className="block text-sm text-spine-muted mb-1">Repository</label>
            <select
              value={repo}
              onChange={(e) => setRepo(e.target.value)}
              className="w-full px-3 py-2 bg-spine-bg border border-spine-border rounded-md text-spine-text text-sm focus:outline-none focus:border-spine-accent"
            >
              {repos.map((r) => (
                <option key={r.key} value={r.key}>
                  {r.key} — {r.description}
                </option>
              ))}
            </select>
          </div>
          {error && <p className="text-spine-danger text-sm mb-4">{error}</p>}
          <div className="flex justify-end gap-3">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm rounded-md border border-spine-border text-spine-text hover:bg-spine-border/50"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 text-sm rounded-md bg-spine-accent text-white hover:bg-spine-accent-hover"
            >
              Create
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Build the landing page**

Replace `frontend/app/page.tsx`:

```tsx
"use client";

import { useState, useEffect, useCallback } from "react";
import Header from "@/components/Header";
import InstanceCard from "@/components/InstanceCard";
import CreateInstanceModal from "@/components/CreateInstanceModal";
import ConfirmDialog from "@/components/ConfirmDialog";
import { listInstances, listRepos, createInstance, deleteInstance } from "@/lib/api";
import type { Instance, Repo } from "@/lib/types";

export default function HomePage() {
  const [instances, setInstances] = useState<Instance[]>([]);
  const [repos, setRepos] = useState<Repo[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const [inst, rp] = await Promise.all([listInstances(), listRepos()]);
    setInstances(inst);
    setRepos(rp);
  }, []);

  useEffect(() => {
    refresh();
    const interval = setInterval(refresh, 5000);
    return () => clearInterval(interval);
  }, [refresh]);

  const handleCreate = async (name: string, repo: string) => {
    await createInstance(name, repo);
    setShowCreate(false);
    refresh();
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    await deleteInstance(deleteTarget);
    setDeleteTarget(null);
    refresh();
  };

  return (
    <div className="min-h-screen">
      <Header
        title="Spine"
        actions={
          <button
            onClick={() => setShowCreate(true)}
            className="px-4 py-2 text-sm rounded-md bg-spine-accent text-white hover:bg-spine-accent-hover"
          >
            New Instance
          </button>
        }
      />
      <main className="p-6">
        {instances.length === 0 ? (
          <div className="text-center py-20 text-spine-muted">
            <p className="text-lg mb-2">No instances yet</p>
            <p className="text-sm">Create one to get started</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
            {instances.map((inst) => (
              <InstanceCard
                key={inst.container_name}
                instance={inst}
                onDelete={setDeleteTarget}
              />
            ))}
          </div>
        )}
      </main>
      <CreateInstanceModal
        open={showCreate}
        repos={repos}
        onClose={() => setShowCreate(false)}
        onCreate={handleCreate}
      />
      <ConfirmDialog
        open={!!deleteTarget}
        title="Delete Instance"
        message="This will stop and remove the container. All sessions and data will be lost."
        confirmLabel="Delete"
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
```

- [ ] **Step 4: Verify it compiles**

```bash
cd frontend && npx tsc --noEmit
```

Expected: No type errors.

- [ ] **Step 5: Commit**

```bash
git add frontend/app/page.tsx frontend/components/InstanceCard.tsx frontend/components/CreateInstanceModal.tsx
git commit -m "feat: landing page with instance grid, create modal, delete confirmation"
```

---

## Task 15: Instance Detail Page — Session List

**Files:**
- Create: `frontend/components/SessionList.tsx`
- Create: `frontend/components/CreateSessionModal.tsx`
- Create: `frontend/app/instances/[name]/page.tsx`

- [ ] **Step 1: Create SessionList**

Create `frontend/components/SessionList.tsx`:

```tsx
"use client";

import StatusBadge from "./StatusBadge";
import type { Session } from "@/lib/types";

interface SessionListProps {
  instanceName: string;
  sessions: Session[];
  onKill: (sessionId: string) => void;
  onDelete: (sessionId: string) => void;
}

export default function SessionList({ instanceName, sessions, onKill, onDelete }: SessionListProps) {
  if (sessions.length === 0) {
    return (
      <div className="text-center py-10 text-spine-muted">
        <p className="text-sm">No sessions yet. Create one to get started.</p>
      </div>
    );
  }

  return (
    <div className="space-y-2">
      {sessions.map((session) => (
        <div
          key={session.id}
          className="flex items-center justify-between bg-spine-surface border border-spine-border rounded-lg px-4 py-3"
        >
          <div className="flex items-center gap-3">
            <span className="text-spine-text font-mono text-sm">{session.session_type}</span>
            <StatusBadge status={session.status} />
            <span className="text-spine-muted text-xs">
              {new Date(session.created_at).toLocaleTimeString()}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <a
              href={`/instances/${encodeURIComponent(instanceName)}/sessions/${encodeURIComponent(session.id)}`}
              target="_blank"
              rel="noopener noreferrer"
              className="px-3 py-1 text-xs rounded-md bg-spine-accent text-white hover:bg-spine-accent-hover"
            >
              Open
            </a>
            {session.status === "running" && (
              <button
                onClick={() => onKill(session.id)}
                className="px-3 py-1 text-xs rounded-md border border-spine-border text-spine-muted hover:text-spine-danger hover:border-spine-danger"
              >
                Kill
              </button>
            )}
            <button
              onClick={() => onDelete(session.id)}
              className="px-3 py-1 text-xs rounded-md border border-spine-border text-spine-muted hover:text-spine-danger hover:border-spine-danger"
            >
              Remove
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
```

- [ ] **Step 2: Create CreateSessionModal**

Create `frontend/components/CreateSessionModal.tsx`:

```tsx
"use client";

import { useState } from "react";
import type { SessionTypeInfo } from "@/lib/types";

interface CreateSessionModalProps {
  open: boolean;
  sessionTypes: Record<string, SessionTypeInfo>;
  onClose: () => void;
  onCreate: (sessionType: string, prompt?: string) => void;
}

export default function CreateSessionModal({
  open,
  sessionTypes,
  onClose,
  onCreate,
}: CreateSessionModalProps) {
  const [selected, setSelected] = useState(Object.keys(sessionTypes)[0] || "");
  const [prompt, setPrompt] = useState("");

  if (!open) return null;

  const isClaudeType = selected && sessionTypes[selected]?.command[0]?.includes("claude");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onCreate(selected, isClaudeType && prompt.trim() ? prompt.trim() : undefined);
    setPrompt("");
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-spine-surface border border-spine-border rounded-lg p-6 max-w-md w-full mx-4">
        <h2 className="text-lg font-semibold text-spine-text mb-4">New Session</h2>
        <form onSubmit={handleSubmit}>
          <div className="mb-4">
            <label className="block text-sm text-spine-muted mb-2">Session Type</label>
            <div className="space-y-2">
              {Object.entries(sessionTypes).map(([key, info]) => (
                <label
                  key={key}
                  className={`flex items-center gap-3 p-3 rounded-md border cursor-pointer ${
                    selected === key
                      ? "border-spine-accent bg-spine-accent/10"
                      : "border-spine-border hover:border-spine-muted"
                  }`}
                >
                  <input
                    type="radio"
                    name="session_type"
                    value={key}
                    checked={selected === key}
                    onChange={() => setSelected(key)}
                    className="sr-only"
                  />
                  <div>
                    <span className="text-spine-text text-sm font-medium">{key}</span>
                    <p className="text-spine-muted text-xs">{info.description}</p>
                  </div>
                </label>
              ))}
            </div>
          </div>
          {isClaudeType && (
            <div className="mb-4">
              <label className="block text-sm text-spine-muted mb-1">
                Initial prompt (optional)
              </label>
              <textarea
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                className="w-full px-3 py-2 bg-spine-bg border border-spine-border rounded-md text-spine-text text-sm focus:outline-none focus:border-spine-accent resize-none"
                rows={3}
                placeholder="e.g., Fix the auth bug in login.py"
              />
            </div>
          )}
          <div className="flex justify-end gap-3">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 text-sm rounded-md border border-spine-border text-spine-text hover:bg-spine-border/50"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="px-4 py-2 text-sm rounded-md bg-spine-accent text-white hover:bg-spine-accent-hover"
            >
              Create
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Create the instance detail page**

Create `frontend/app/instances/[name]/page.tsx`:

```tsx
"use client";

import { useState, useEffect, useCallback } from "react";
import { useParams } from "next/navigation";
import Header from "@/components/Header";
import StatusBadge from "@/components/StatusBadge";
import SessionList from "@/components/SessionList";
import CreateSessionModal from "@/components/CreateSessionModal";
import ConfirmDialog from "@/components/ConfirmDialog";
import {
  getInstance,
  listSessions,
  listRepos,
  createSession,
  killSession,
  deleteSession,
  deleteInstance,
  getVSCodeStatus,
  startVSCode,
} from "@/lib/api";
import type { Instance, Session, Repo } from "@/lib/types";

export default function InstanceDetailPage() {
  const params = useParams<{ name: string }>();
  const instanceName = decodeURIComponent(params.name);

  const [instance, setInstance] = useState<Instance | null>(null);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [repos, setRepos] = useState<Repo[]>([]);
  const [showCreateSession, setShowCreateSession] = useState(false);
  const [deleteConfirm, setDeleteConfirm] = useState(false);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [inst, sess, rp] = await Promise.all([
        getInstance(instanceName),
        listSessions(instanceName),
        listRepos(),
      ]);
      setInstance(inst);
      setSessions(sess);
      setRepos(rp);
    } catch {
      setError("Instance not found");
    }
  }, [instanceName]);

  useEffect(() => {
    refresh();
    const interval = setInterval(refresh, 5000);
    return () => clearInterval(interval);
  }, [refresh]);

  const repo = repos.find((r) => r.key === instance?.repo);

  const handleCreateSession = async (sessionType: string, prompt?: string) => {
    await createSession(instanceName, sessionType, prompt);
    setShowCreateSession(false);
    refresh();
  };

  const handleKillSession = async (sessionId: string) => {
    await killSession(instanceName, sessionId);
    refresh();
  };

  const handleDeleteSession = async (sessionId: string) => {
    await deleteSession(instanceName, sessionId);
    refresh();
  };

  const handleDeleteInstance = async () => {
    await deleteInstance(instanceName);
    window.location.href = "/";
  };

  const handleOpenVSCode = async () => {
    const status = await getVSCodeStatus(instanceName);
    if (!status.running) {
      await startVSCode(instanceName);
    }
    window.open(`/instances/${encodeURIComponent(instanceName)}/vscode`, "_blank");
  };

  if (error) {
    return (
      <div className="min-h-screen">
        <Header title="Instance Not Found" backHref="/" backLabel="Instances" />
        <div className="p-6 text-spine-muted text-center">{error}</div>
      </div>
    );
  }

  if (!instance) {
    return (
      <div className="min-h-screen">
        <Header title="Loading..." backHref="/" backLabel="Instances" />
      </div>
    );
  }

  return (
    <div className="min-h-screen">
      <Header
        title={instance.name}
        backHref="/"
        backLabel="Instances"
        actions={
          <div className="flex items-center gap-2">
            <button
              onClick={handleOpenVSCode}
              className="px-4 py-2 text-sm rounded-md border border-spine-border text-spine-text hover:bg-spine-border/50"
            >
              Open VS Code
            </button>
            <button
              onClick={() => setShowCreateSession(true)}
              className="px-4 py-2 text-sm rounded-md bg-spine-accent text-white hover:bg-spine-accent-hover"
            >
              New Session
            </button>
            <button
              onClick={() => setDeleteConfirm(true)}
              className="px-4 py-2 text-sm rounded-md border border-spine-danger text-spine-danger hover:bg-spine-danger/10"
            >
              Delete
            </button>
          </div>
        }
      />
      <main className="p-6">
        <div className="flex items-center gap-3 mb-6">
          <StatusBadge status={instance.status} />
          <span className="text-spine-muted text-sm">{instance.repo}</span>
          {instance.vscode_status === "running" && (
            <span className="text-spine-muted text-xs">(VS Code running)</span>
          )}
        </div>
        <SessionList
          instanceName={instanceName}
          sessions={sessions}
          onKill={handleKillSession}
          onDelete={handleDeleteSession}
        />
      </main>
      {repo && (
        <CreateSessionModal
          open={showCreateSession}
          sessionTypes={repo.session_types}
          onClose={() => setShowCreateSession(false)}
          onCreate={handleCreateSession}
        />
      )}
      <ConfirmDialog
        open={deleteConfirm}
        title="Delete Instance"
        message="This will stop and remove the container. All sessions and data will be lost."
        confirmLabel="Delete"
        onConfirm={handleDeleteInstance}
        onCancel={() => setDeleteConfirm(false)}
      />
    </div>
  );
}
```

- [ ] **Step 4: Verify it compiles**

```bash
cd frontend && npx tsc --noEmit
```

Expected: No type errors.

- [ ] **Step 5: Commit**

```bash
git add frontend/app/instances/ frontend/components/SessionList.tsx frontend/components/CreateSessionModal.tsx
git commit -m "feat: instance detail page with session list, create/kill/delete actions"
```

---

## Task 16: Terminal Session Page

**Files:**
- Create: `frontend/components/TerminalView.tsx`
- Create: `frontend/app/instances/[name]/sessions/[id]/page.tsx`

- [ ] **Step 1: Create TerminalView component**

Create `frontend/components/TerminalView.tsx`:

```tsx
"use client";

import { useEffect, useRef, useCallback } from "react";
import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import "@xterm/xterm/css/xterm.css";
import { getSessionOutput, resizeSession } from "@/lib/api";

interface TerminalViewProps {
  instanceName: string;
  sessionId: string;
}

export default function TerminalView({ instanceName, sessionId }: TerminalViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const termRef = useRef<Terminal | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const fitRef = useRef<FitAddon | null>(null);

  const connect = useCallback(() => {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws/instances/${encodeURIComponent(instanceName)}/sessions/${encodeURIComponent(sessionId)}`;
    const ws = new WebSocket(wsUrl);
    ws.binaryType = "arraybuffer";

    ws.onopen = () => {
      // WebSocket connected — live data flows from here
    };

    ws.onmessage = (event) => {
      const data = event.data instanceof ArrayBuffer
        ? new Uint8Array(event.data)
        : new TextEncoder().encode(event.data);
      termRef.current?.write(data);
    };

    ws.onclose = () => {
      termRef.current?.writeln("\r\n\x1b[33m[Disconnected — reconnecting...]\x1b[0m");
      // Exponential backoff reconnect
      setTimeout(() => {
        if (termRef.current) connect();
      }, 2000);
    };

    wsRef.current = ws;
  }, [instanceName, sessionId]);

  useEffect(() => {
    if (!containerRef.current) return;

    const term = new Terminal({
      theme: {
        background: "#0d1117",
        foreground: "#e6edf3",
        cursor: "#e6edf3",
        selectionBackground: "#1f6feb40",
        black: "#484f58",
        red: "#ff7b72",
        green: "#3fb950",
        yellow: "#d29922",
        blue: "#58a6ff",
        magenta: "#bc8cff",
        cyan: "#39d353",
        white: "#b1bac4",
      },
      fontSize: 14,
      fontFamily: "'JetBrains Mono', 'Fira Code', 'Cascadia Code', Menlo, monospace",
      cursorBlink: true,
      convertEol: true,
    });

    const fit = new FitAddon();
    term.loadAddon(fit);
    term.open(containerRef.current);
    fit.fit();

    termRef.current = term;
    fitRef.current = fit;

    // Send user input to WebSocket
    term.onData((data) => {
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(new TextEncoder().encode(data));
      }
    });

    // Load history first, then connect WebSocket
    getSessionOutput(instanceName, sessionId)
      .then((output) => {
        if (output.output) {
          term.write(output.output);
        }
        connect();
      })
      .catch(() => {
        connect();
      });

    // Resize handling
    const observer = new ResizeObserver(() => {
      fit.fit();
      const dims = fit.proposeDimensions();
      if (dims) {
        resizeSession(instanceName, sessionId, dims.cols, dims.rows).catch(() => {});
      }
    });
    observer.observe(containerRef.current);

    return () => {
      observer.disconnect();
      wsRef.current?.close();
      term.dispose();
    };
  }, [instanceName, sessionId, connect]);

  return <div ref={containerRef} className="xterm-container w-full h-full" />;
}
```

- [ ] **Step 2: Create the terminal session page**

Create `frontend/app/instances/[name]/sessions/[id]/page.tsx`:

```tsx
"use client";

import { useState, useEffect } from "react";
import { useParams } from "next/navigation";
import dynamic from "next/dynamic";
import Header from "@/components/Header";
import { getSession, killSession } from "@/lib/api";
import type { Session } from "@/lib/types";

const TerminalView = dynamic(() => import("@/components/TerminalView"), {
  ssr: false,
  loading: () => (
    <div className="flex items-center justify-center h-full text-spine-muted">
      Loading terminal...
    </div>
  ),
});

export default function SessionPage() {
  const params = useParams<{ name: string; id: string }>();
  const instanceName = decodeURIComponent(params.name);
  const sessionId = decodeURIComponent(params.id);
  const [session, setSession] = useState<Session | null>(null);

  useEffect(() => {
    getSession(instanceName, sessionId).then(setSession).catch(() => {});
  }, [instanceName, sessionId]);

  useEffect(() => {
    if (session) {
      document.title = `${session.session_type} — ${instanceName}`;
    }
  }, [session, instanceName]);

  const handleKill = async () => {
    await killSession(instanceName, sessionId);
    const updated = await getSession(instanceName, sessionId);
    setSession(updated);
  };

  return (
    <div className="h-screen flex flex-col">
      <Header
        title={session?.session_type || "Session"}
        backHref={`/instances/${encodeURIComponent(instanceName)}`}
        backLabel={instanceName}
        actions={
          session?.status === "running" ? (
            <button
              onClick={handleKill}
              className="px-3 py-1.5 text-xs rounded-md border border-spine-danger text-spine-danger hover:bg-spine-danger/10"
            >
              Kill
            </button>
          ) : null
        }
      />
      <div className="flex-1 p-2 bg-spine-bg">
        <TerminalView instanceName={instanceName} sessionId={sessionId} />
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Verify it compiles**

```bash
cd frontend && npx tsc --noEmit
```

Expected: No type errors.

- [ ] **Step 4: Commit**

```bash
git add frontend/components/TerminalView.tsx frontend/app/instances/\[name\]/sessions/
git commit -m "feat: full-screen terminal page with history loading and WebSocket"
```

---

## Task 17: VS Code Page and Proxy

**Files:**
- Create: `frontend/components/VSCodeView.tsx`
- Create: `frontend/app/instances/[name]/vscode/page.tsx`
- Create: `frontend/proxy/vscode-proxy.ts`
- Create: `frontend/middleware.ts`

- [ ] **Step 1: Create VSCodeView component**

Create `frontend/components/VSCodeView.tsx`:

```tsx
"use client";

import { useState, useEffect } from "react";
import { getVSCodeStatus, startVSCode } from "@/lib/api";

interface VSCodeViewProps {
  instanceName: string;
}

export default function VSCodeView({ instanceName }: VSCodeViewProps) {
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;

    async function waitForVSCode() {
      try {
        const status = await getVSCodeStatus(instanceName);
        if (!status.running) {
          await startVSCode(instanceName);
        }
        // Poll until ready
        for (let i = 0; i < 30; i++) {
          if (cancelled) return;
          const s = await getVSCodeStatus(instanceName);
          if (s.running) {
            setReady(true);
            return;
          }
          await new Promise((r) => setTimeout(r, 1000));
        }
        setError("VS Code failed to start");
      } catch {
        setError("Failed to connect to VS Code");
      }
    }

    waitForVSCode();
    return () => { cancelled = true; };
  }, [instanceName]);

  if (error) {
    return (
      <div className="flex items-center justify-center h-full text-spine-danger">
        {error}
      </div>
    );
  }

  if (!ready) {
    return (
      <div className="flex items-center justify-center h-full text-spine-muted">
        Starting VS Code...
      </div>
    );
  }

  return (
    <iframe
      src={`/vscode/${encodeURIComponent(instanceName)}/`}
      className="w-full h-full border-0"
      allow="clipboard-read; clipboard-write"
    />
  );
}
```

- [ ] **Step 2: Create the VS Code page**

Create `frontend/app/instances/[name]/vscode/page.tsx`:

```tsx
"use client";

import { useEffect } from "react";
import { useParams } from "next/navigation";
import dynamic from "next/dynamic";
import Header from "@/components/Header";

const VSCodeView = dynamic(() => import("@/components/VSCodeView"), {
  ssr: false,
  loading: () => (
    <div className="flex items-center justify-center h-full text-spine-muted">
      Loading VS Code...
    </div>
  ),
});

export default function VSCodePage() {
  const params = useParams<{ name: string }>();
  const instanceName = decodeURIComponent(params.name);

  useEffect(() => {
    document.title = `VS Code — ${instanceName}`;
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
```

- [ ] **Step 3: Create the VS Code reverse proxy route**

Create `frontend/app/vscode/[name]/[...path]/route.ts`:

```typescript
import { NextRequest, NextResponse } from "next/server";

const API_URL = process.env.API_URL || "http://localhost:8000";

async function getContainerIp(instanceName: string): Promise<string | null> {
  try {
    const res = await fetch(`${API_URL}/api/instances/${encodeURIComponent(instanceName)}`);
    if (!res.ok) return null;
    const data = await res.json();
    return data.container_ip;
  } catch {
    return null;
  }
}

async function proxyRequest(request: NextRequest, params: { name: string; path: string[] }) {
  const instanceName = params.name;
  const ip = await getContainerIp(instanceName);
  if (!ip) {
    return NextResponse.json({ error: "Instance not found or no IP" }, { status: 502 });
  }

  const pathSegments = params.path || [];
  const targetPath = "/" + pathSegments.join("/");
  const targetUrl = `http://${ip}:8080${targetPath}${request.nextUrl.search}`;

  const headers = new Headers(request.headers);
  headers.set("Host", `${ip}:8080`);
  headers.delete("connection");

  try {
    const res = await fetch(targetUrl, {
      method: request.method,
      headers,
      body: request.body,
      // @ts-expect-error -- duplex needed for streaming body
      duplex: "half",
    });

    const responseHeaders = new Headers(res.headers);
    return new NextResponse(res.body, {
      status: res.status,
      headers: responseHeaders,
    });
  } catch {
    return NextResponse.json({ error: "Proxy error" }, { status: 502 });
  }
}

export async function GET(request: NextRequest, { params }: { params: Promise<{ name: string; path: string[] }> }) {
  return proxyRequest(request, await params);
}

export async function POST(request: NextRequest, { params }: { params: Promise<{ name: string; path: string[] }> }) {
  return proxyRequest(request, await params);
}

export async function PUT(request: NextRequest, { params }: { params: Promise<{ name: string; path: string[] }> }) {
  return proxyRequest(request, await params);
}

export async function DELETE(request: NextRequest, { params }: { params: Promise<{ name: string; path: string[] }> }) {
  return proxyRequest(request, await params);
}
```

- [ ] **Step 4: Add WebSocket middleware for /ws proxying**

Create `frontend/middleware.ts`:

```typescript
import { NextRequest, NextResponse } from "next/server";

export function middleware(request: NextRequest) {
  // Proxy WebSocket connections to the API backend
  if (request.nextUrl.pathname.startsWith("/ws/")) {
    const apiUrl = process.env.API_URL || "http://api:8000";
    const target = `${apiUrl}${request.nextUrl.pathname}${request.nextUrl.search}`;
    return NextResponse.rewrite(new URL(target));
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/ws/:path*"],
};
```

- [ ] **Step 5: Verify it compiles**

```bash
cd frontend && npx tsc --noEmit
```

Expected: No type errors.

- [ ] **Step 6: Commit**

```bash
git add frontend/components/VSCodeView.tsx frontend/app/instances/ frontend/app/vscode/ frontend/middleware.ts
git commit -m "feat: VS Code page with iframe, reverse proxy route, WebSocket middleware"
```

---

## Task 18: New Dockerfile.web for Next.js

**Files:**
- Create: `docker/Dockerfile.web`

- [ ] **Step 1: Create Dockerfile.web**

Create `docker/Dockerfile.web`:

```dockerfile
# Spine Web Frontend — Next.js app
FROM node:22-slim

WORKDIR /app

COPY frontend/package*.json ./
RUN npm ci --production=false

COPY frontend/ .
RUN npm run build

EXPOSE 3000

CMD ["npm", "start"]
```

- [ ] **Step 2: Commit**

```bash
git add docker/Dockerfile.web
git commit -m "feat: add Dockerfile.web for Next.js frontend service"
```

---

## Task 19: Update web.sh for Two-Service Architecture

**Files:**
- Modify: `web.sh`

- [ ] **Step 1: Update web.sh**

Replace `web.sh`:

```bash
#!/usr/bin/env bash
# web.sh — One command to start Spine Web.
#
# Builds the base image (if needed), starts the web + api services, and opens the browser.
#
# Usage:
#   ./web.sh              # Start spine-web
#   ./web.sh --reset      # Rebuild everything from scratch
#   ./web.sh --rebuild    # Rebuild images then start
set -euo pipefail

BASE_IMAGE="spine-web-base:latest"
WEB_COMPOSE="docker/docker-compose.yml"
URL="http://localhost:9000"

# ── Handle flags ───────────────────────────────────────────────────────
FORCE_BUILD=false

while [[ "${1:-}" == --* ]]; do
    case "$1" in
        --reset)
            echo "Tearing down spine-web..."
            docker compose -f "${WEB_COMPOSE}" down 2>/dev/null || true
            echo "Removing base image..."
            docker rmi "${BASE_IMAGE}" 2>/dev/null || true
            FORCE_BUILD=true
            shift
            ;;
        --rebuild)
            FORCE_BUILD=true
            shift
            ;;
        *)
            break
            ;;
    esac
done

# ── Build base image if it doesn't exist ───────────────────────────────
if [[ "${FORCE_BUILD}" == "true" ]] || ! docker image inspect "${BASE_IMAGE}" &>/dev/null; then
    echo "Building base image (${BASE_IMAGE})..."
    docker build -f docker/Dockerfile.base -t "${BASE_IMAGE}" .
else
    echo "Base image exists. Skipping build. (Use --rebuild to force)"
fi

# ── Build and start spine-web ──────────────────────────────────────────
echo "Starting spine-web (api + web)..."
if [[ "${FORCE_BUILD}" == "true" ]]; then
    docker compose -f "${WEB_COMPOSE}" up --build -d
else
    docker compose -f "${WEB_COMPOSE}" up -d
fi

# ── Open browser ───────────────────────────────────────────────────────
echo "Spine Web is running at ${URL}"
if command -v open &>/dev/null; then
    open "${URL}"
elif command -v xdg-open &>/dev/null; then
    xdg-open "${URL}"
fi
```

- [ ] **Step 2: Commit**

```bash
git add web.sh
git commit -m "chore: update web.sh for two-service architecture"
```

---

## Task 20: Update CLAUDE.md and README.md

**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 1: Update CLAUDE.md**

Update the project structure section, running locally section, and architecture section to reflect:
- Two-service architecture (web + api)
- Next.js frontend at `frontend/`
- FastAPI API at `backend/`
- New Dockerfile names (Dockerfile.web for Next.js, Dockerfile.api for FastAPI)
- code-server integration
- File-backed session logging
- New pages and routing

Key changes:
- Project structure: update to show `frontend/app/`, `frontend/components/`, `frontend/lib/`
- Running tests: add `cd frontend && npm test` for frontend
- Running locally: same `web.sh` usage
- Architecture: describe Next.js → FastAPI → Docker three-layer system
- Add section on code-server
- Add section on session persistence

- [ ] **Step 2: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: update CLAUDE.md for Next.js + FastAPI two-service architecture"
```

---

## Task 21: Integration Smoke Test

- [ ] **Step 1: Run full backend test suite**

```bash
cd backend && python -m pytest tests/ -v
```

Expected: All tests PASS.

- [ ] **Step 2: Build Next.js frontend**

```bash
cd frontend && npm run build
```

Expected: Build succeeds with no errors.

- [ ] **Step 3: Verify Docker compose config**

```bash
docker compose -f docker/docker-compose.yml config
```

Expected: Valid compose configuration printed.

- [ ] **Step 4: Final commit if any fixes were needed**

```bash
git add -A
git status
# Only commit if there are changes
git diff --cached --quiet || git commit -m "fix: resolve integration issues from smoke test"
```
