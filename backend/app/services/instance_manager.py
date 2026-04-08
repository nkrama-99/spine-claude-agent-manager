import os
import socket
import uuid
from datetime import datetime, timezone
from typing import Optional

import docker
import docker.errors

from app.services.docker_manager import DockerManager
from app.services.session_store import SessionStore

LABEL_INSTANCE = "spine-web.instance"
LABEL_DISPLAY_NAME = "spine-web.display_name"
LABEL_REPO = "spine-web.repo"
NAME_PREFIX = "spine-web"

_EXCLUDE_ENV = frozenset({
    "PATH", "HOME", "HOSTNAME", "TERM", "SHLVL", "PWD", "OLDPWD", "_",
    "DEBIAN_FRONTEND", "LANG", "LC_ALL", "LC_CTYPE", "GPG_AGENT_INFO",
    "SSH_AUTH_SOCK", "SHELL", "USER", "LOGNAME", "MAIL",
    "NPM_CONFIG_PREFIX", "PYTHONDONTWRITEBYTECODE", "PYTHONUNBUFFERED",
    "LESSCLOSE", "LESSOPEN", "LS_COLORS",
})


def _build_container_env() -> dict[str, str]:
    env = {"DISABLE_AUTOUPDATER": "1"}
    for key, val in os.environ.items():
        if key not in _EXCLUDE_ENV:
            env[key] = val
    return env


class InstanceManager:
    def __init__(self, client: Optional[docker.DockerClient] = None, config: Optional[dict] = None):
        self._client = client or docker.from_env()
        self._config = config or {}
        self._registry: dict[str, dict] = {}
        self._api_network = self._detect_network()

    def _detect_network(self) -> str:
        """Find the Docker network this container is on, falling back to bridge."""
        hostname = socket.gethostname()
        try:
            container = self._client.containers.get(hostname)
            networks = container.attrs.get("NetworkSettings", {}).get("Networks", {})
            for name in networks:
                if name != "bridge":
                    return name
        except (docker.errors.NotFound, docker.errors.APIError):
            pass
        return "bridge"

    def create_instance(self, display_name: str, repo_key: str) -> dict:
        repos = self._config.get("repos", {})
        if repo_key not in repos:
            raise ValueError(f"Repo '{repo_key}' not found in config")
        base_image = self._config["base_image"]
        suffix = uuid.uuid4().hex[:6]
        container_name = f"{NAME_PREFIX}-{display_name}-{suffix}"
        container = self._client.containers.run(
            image=base_image, name=container_name, detach=True, stdin_open=True, tty=True,
            environment=_build_container_env(),
            labels={LABEL_INSTANCE: "true", LABEL_DISPLAY_NAME: display_name, LABEL_REPO: repo_key},
            network=self._api_network,
        )
        dm = DockerManager(client=self._client, container_name=container_name)
        ss = SessionStore()
        self._registry[container_name] = {
            "display_name": display_name, "container_name": container_name, "repo": repo_key,
            "docker_manager": dm, "session_store": ss, "vscode_exec_id": None,
            "created_at": datetime.now(timezone.utc).isoformat(), "_container": container,
        }
        return self._to_response(container_name)

    def setup_instance(self, container_name: str) -> None:
        entry = self._registry.get(container_name)
        if not entry:
            return
        repo_key = entry["repo"]
        repo_config = self._config.get("repos", {}).get(repo_key, {})
        url = repo_config.get("url", "")
        branch = repo_config.get("branch", "main")
        workdir = repo_config.get("workdir", f"/workspace/{repo_key}")
        setup_commands = repo_config.get("setup_commands", [])
        container = self._client.containers.get(container_name)
        gitlab_token = os.environ.get("GITLAB_TOKEN", "")
        if gitlab_token:
            container.exec_run(
                cmd=["git", "config", "--global",
                     f"url.https://oauth2:{gitlab_token}@gitlab.com/.insteadOf", "git@gitlab.com:"],
                user="dev",
            )
        container.exec_run(cmd=["git", "clone", "--branch", branch, url, workdir], user="dev")
        for cmd in setup_commands:
            if cmd:
                container.exec_run(cmd=["bash", "-c", cmd], workdir=workdir, user="dev")
        # Pre-seed Claude Code onboarding state so interactive mode skips the
        # account picker when authenticating via CLAUDE_CODE_OAUTH_TOKEN.
        container.exec_run(
            cmd=["python3", "-c", (
                "import json, os\n"
                "p = os.path.expanduser('~/.claude.json')\n"
                "d = json.load(open(p)) if os.path.isfile(p) else {}\n"
                "if not d.get('hasCompletedOnboarding'):\n"
                "    d['hasCompletedOnboarding'] = True\n"
                "    d.setdefault('theme', 'dark')\n"
                "    json.dump(d, open(p, 'w'), indent=2)\n"
            )],
            user="dev",
        )
        # Set VS Code dark theme
        container.exec_run(
            cmd=["python3", "-c", (
                "import json, os\n"
                "d = os.path.expanduser('~/.local/share/code-server/User')\n"
                "os.makedirs(d, exist_ok=True)\n"
                "p = os.path.join(d, 'settings.json')\n"
                "s = json.load(open(p)) if os.path.isfile(p) else {}\n"
                "s['workbench.colorTheme'] = 'Default Dark Modern'\n"
                "json.dump(s, open(p, 'w'), indent=2)\n"
            )],
            user="dev",
        )
        self.start_code_server(container_name)

    def delete_instance(self, container_name: str) -> None:
        if container_name not in self._registry:
            raise KeyError(f"Instance not found: {container_name}")
        try:
            container = self._client.containers.get(container_name)
            container.stop()
            container.remove(force=True)
        except docker.errors.NotFound:
            pass
        del self._registry[container_name]

    def get_instance(self, container_name: str) -> Optional[dict]:
        if container_name not in self._registry:
            return None
        return self._to_response(container_name)

    def list_instances(self) -> list[dict]:
        return [self._to_response(name) for name in self._registry]

    def get_repo_key(self, container_name: str) -> Optional[str]:
        entry = self._registry.get(container_name)
        return entry["repo"] if entry else None

    def get_docker_manager(self, container_name: str) -> DockerManager:
        return self._registry[container_name]["docker_manager"]

    def get_session_store(self, container_name: str) -> SessionStore:
        return self._registry[container_name]["session_store"]

    def discover(self) -> None:
        try:
            containers = self._client.containers.list(all=True)
        except docker.errors.APIError:
            return
        for container in containers:
            name = container.name
            if name in self._registry:
                continue
            if container.labels.get(LABEL_INSTANCE) != "true":
                continue
            display_name = container.labels.get(LABEL_DISPLAY_NAME, name)
            repo_key = container.labels.get(LABEL_REPO, "")
            dm = DockerManager(client=self._client, container_name=name)
            ss = SessionStore()
            started_at = container.attrs.get("State", {}).get("StartedAt")
            self._registry[name] = {
                "display_name": display_name, "container_name": name, "repo": repo_key,
                "docker_manager": dm, "session_store": ss, "vscode_exec_id": None,
                "created_at": started_at, "_container": container,
            }
            if container.status == "running":
                # Ensure discovered containers are on the API network
                networks = container.attrs.get("NetworkSettings", {}).get("Networks", {})
                if self._api_network not in networks:
                    try:
                        net = self._client.networks.get(self._api_network)
                        net.connect(container)
                    except docker.errors.APIError:
                        pass
                self.start_code_server(name)

    def start_code_server(self, container_name: str) -> None:
        entry = self._registry.get(container_name)
        if not entry:
            return
        if self.get_vscode_status(container_name) == "running":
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

    def get_vscode_status(self, container_name: str) -> str:
        ip = self.get_container_ip(container_name)
        if not ip:
            return "stopped"
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(1)
            sock.connect((ip, 8080))
            sock.close()
            return "running"
        except (OSError, socket.timeout):
            return "stopped"

    def get_container_ip(self, container_name: str) -> str | None:
        entry = self._registry.get(container_name)
        if not entry:
            return None
        dm = entry["docker_manager"]
        return dm.get_container_ip(preferred_network=self._api_network)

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
