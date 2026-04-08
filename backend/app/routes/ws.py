import asyncio
import os
from typing import Optional
import docker.errors
import websockets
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


@router.websocket("/ws/instances/{name}/vscode/{path:path}")
async def ws_vscode(websocket: WebSocket, name: str, path: str):
    """Bidirectional WebSocket proxy to code-server inside the container."""
    instance = _instance_manager.get_instance(name)
    if instance is None:
        await websocket.accept()
        await websocket.close(code=4004, reason="Instance not found")
        return
    ip = _instance_manager.get_container_ip(name)
    if not ip:
        await websocket.accept()
        await websocket.close(code=4004, reason="Container IP not available")
        return
    query = websocket.scope.get("query_string", b"").decode()
    target = f"ws://{ip}:8080/{path}"
    if query:
        target += f"?{query}"
    await websocket.accept()
    try:
        async with websockets.connect(target, max_size=None) as upstream:
            async def client_to_upstream():
                try:
                    while True:
                        data = await websocket.receive()
                        if "text" in data:
                            await upstream.send(data["text"])
                        elif "bytes" in data and data["bytes"]:
                            await upstream.send(data["bytes"])
                except (WebSocketDisconnect, asyncio.CancelledError):
                    pass

            async def upstream_to_client():
                try:
                    async for msg in upstream:
                        if isinstance(msg, bytes):
                            await websocket.send_bytes(msg)
                        else:
                            await websocket.send_text(msg)
                except (WebSocketDisconnect, asyncio.CancelledError):
                    pass

            tasks = [
                asyncio.create_task(client_to_upstream()),
                asyncio.create_task(upstream_to_client()),
            ]
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for t in tasks:
                t.cancel()
    except Exception:
        pass
