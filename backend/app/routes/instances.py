import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from app.models import (
    InstanceCreate, InstanceResponse, RepoResponse, SessionCreate,
    SessionResponse, SessionOutput, SessionTypeInfo, ResizeRequest,
)

router = APIRouter(tags=["instances"])
_instance_manager = None
_config = None
_sockets: dict[tuple[str, str], object] = {}


def init(instance_manager, config):
    global _instance_manager, _config
    _instance_manager = instance_manager
    _config = config


def _require_instance(name: str):
    instance = _instance_manager.get_instance(name)
    if instance is None:
        raise HTTPException(status_code=404, detail="Instance not found")
    return instance


def _build_cmd(repo_key: str, session_type: str, prompt: str | None) -> list[str]:
    repos = _config.get("repos", {})
    repo = repos.get(repo_key, {})
    session_types = repo.get("session_types", {})
    if session_type not in session_types:
        raise HTTPException(status_code=400, detail=f"Session type '{session_type}' not found for repo '{repo_key}'")
    cmd = list(session_types[session_type]["command"])
    if prompt and "claude" in cmd[0]:
        cmd.extend(["-p", prompt])
    return cmd


def _get_workdir(repo_key: str) -> str:
    repos = _config.get("repos", {})
    repo = repos.get(repo_key, {})
    return repo.get("workdir", f"/workspace/{repo_key}")


@router.get("/api/repos", response_model=list[RepoResponse])
def list_repos():
    repos = _config.get("repos", {})
    return [
        RepoResponse(
            key=key, url=repo["url"], description=repo["description"], branch=repo["branch"],
            session_types={
                st_key: SessionTypeInfo(command=st["command"], description=st["description"])
                for st_key, st in repo.get("session_types", {}).items()
            },
        )
        for key, repo in repos.items()
    ]


@router.post("/api/instances", status_code=201, response_model=InstanceResponse)
def create_instance(req: InstanceCreate):
    try:
        instance = _instance_manager.create_instance(req.name, req.repo)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    try:
        _instance_manager.setup_instance(instance["container_name"])
    except Exception:
        pass
    return _instance_to_response(instance)


def _instance_to_response(i: dict) -> InstanceResponse:
    return InstanceResponse(
        name=i["display_name"], container_name=i["container_name"],
        repo=i["repo"], status=i["status"], created_at=i.get("created_at"),
        vscode_status=i.get("vscode_status"), container_ip=i.get("container_ip"),
    )


@router.get("/api/instances", response_model=list[InstanceResponse])
def list_instances():
    return [_instance_to_response(i) for i in _instance_manager.list_instances()]


@router.get("/api/instances/{name}", response_model=InstanceResponse)
def get_instance(name: str):
    instance = _require_instance(name)
    return _instance_to_response(instance)


@router.delete("/api/instances/{name}", status_code=204)
def delete_instance(name: str):
    from app.routes.ws import cleanup_relays_for_instance
    cleanup_relays_for_instance(name)
    keys_to_remove = [k for k in _sockets if k[0] == name]
    for key in keys_to_remove:
        sock = _sockets.pop(key, None)
        if sock:
            try:
                sock.close()
            except OSError:
                pass
    try:
        _instance_manager.delete_instance(name)
    except KeyError:
        raise HTTPException(status_code=404, detail="Instance not found")
    return Response(status_code=204)


@router.post("/api/instances/{name}/sessions", status_code=201, response_model=SessionResponse)
def create_session(name: str, req: SessionCreate):
    _require_instance(name)
    repo_key = _instance_manager.get_repo_key(name)
    dm = _instance_manager.get_docker_manager(name)
    ss = _instance_manager.get_session_store(name)
    try:
        cmd = _build_cmd(repo_key, req.session_type, req.prompt)
        workdir = _get_workdir(repo_key)
        exec_id, sock = dm.exec_create_and_start(cmd=cmd, workdir=workdir)
        session = ss.create(session_type=req.session_type, exec_id=exec_id)
        _sockets[(name, session["id"])] = sock
        return SessionResponse(id=session["id"], session_type=session["type"],
                               status=session["status"], created_at=session["created_at"])
    except RuntimeError as e:
        if "Max sessions" in str(e):
            raise HTTPException(status_code=429, detail=str(e))
        raise


@router.get("/api/instances/{name}/sessions", response_model=list[SessionResponse])
def list_sessions(name: str):
    _require_instance(name)
    ss = _instance_manager.get_session_store(name)
    return [SessionResponse(id=s["id"], session_type=s["type"], status=s["status"], created_at=s["created_at"])
            for s in ss.list_all()]


@router.get("/api/instances/{name}/sessions/{session_id}", response_model=SessionResponse)
def get_session(name: str, session_id: str):
    _require_instance(name)
    ss = _instance_manager.get_session_store(name)
    session = ss.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return SessionResponse(id=session["id"], session_type=session["type"],
                           status=session["status"], created_at=session["created_at"])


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


@router.post("/api/instances/{name}/sessions/{session_id}/kill")
def kill_session(name: str, session_id: str):
    _require_instance(name)
    ss = _instance_manager.get_session_store(name)
    session = ss.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    ss.update_status(session_id, "stopped")
    return {"status": "stopped"}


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


@router.api_route("/api/instances/{name}/vscode/proxy/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def vscode_proxy(name: str, path: str, request: Request):
    """Proxy requests to the code-server running inside the dev container."""
    _require_instance(name)
    ip = _instance_manager.get_container_ip(name)
    if not ip:
        raise HTTPException(status_code=502, detail="Container IP not available")
    target_url = f"http://{ip}:8080/{path}"
    if request.url.query:
        target_url += f"?{request.url.query}"
    body = await request.body()
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            resp = await client.request(
                method=request.method,
                url=target_url,
                headers={k: v for k, v in request.headers.items()
                         if k.lower() not in ("host", "connection", "transfer-encoding",
                                              "accept-encoding")},
                content=body if body else None,
            )
            response_headers = {k: v for k, v in resp.headers.items()
                                if k.lower() not in ("transfer-encoding", "content-length",
                                                      "content-encoding", "connection")}
            return Response(
                content=resp.content,
                status_code=resp.status_code,
                headers=response_headers,
            )
        except (httpx.ConnectError, httpx.ConnectTimeout):
            raise HTTPException(status_code=502, detail="code-server not reachable")


@router.delete("/api/instances/{name}/sessions/{session_id}", status_code=204)
def delete_session(name: str, session_id: str):
    from app.routes.ws import cleanup_relay
    _require_instance(name)
    ss = _instance_manager.get_session_store(name)
    cleanup_relay(name, session_id)
    sock = _sockets.pop((name, session_id), None)
    if sock is not None:
        try:
            sock.close()
        except OSError:
            pass
    if not ss.delete(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    return Response(status_code=204)


@router.post("/api/instances/{name}/sessions/{session_id}/resize", status_code=204)
def resize_session(name: str, session_id: str, req: ResizeRequest):
    _require_instance(name)
    dm = _instance_manager.get_docker_manager(name)
    ss = _instance_manager.get_session_store(name)
    session = ss.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    dm.exec_resize(session["exec_id"], rows=req.rows, cols=req.cols)
    return Response(status_code=204)
