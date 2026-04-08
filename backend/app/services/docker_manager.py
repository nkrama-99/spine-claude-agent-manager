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

    def exec_run_detached(self, cmd: list[str], workdir: str = "/workspace", user: str = "") -> str:
        kwargs = dict(
            cmd=cmd, tty=False, stdin=False, stdout=True, stderr=True, workdir=workdir,
        )
        if user:
            kwargs["user"] = user
        exec_id = self._client.api.exec_create(self._container_name, **kwargs)["Id"]
        self._client.api.exec_start(exec_id, detach=True)
        return exec_id

    def exec_resize(self, exec_id: str, rows: int, cols: int) -> None:
        self._client.api.exec_resize(exec_id, height=rows, width=cols)

    def exec_inspect(self, exec_id: str) -> dict:
        return self._client.api.exec_inspect(exec_id)

    def exec_kill(self, pid: int) -> None:
        container = self._client.containers.get(self._container_name)
        container.exec_run(cmd=["kill", "-TERM", str(pid)])

    def get_container_ip(self, preferred_network: str = "") -> Optional[str]:
        try:
            container = self._client.containers.get(self._container_name)
            networks = container.attrs.get("NetworkSettings", {}).get("Networks", {})
            if preferred_network and preferred_network in networks:
                ip = networks[preferred_network].get("IPAddress")
                if ip:
                    return ip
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
