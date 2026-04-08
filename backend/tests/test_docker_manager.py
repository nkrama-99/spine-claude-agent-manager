import pytest
from unittest.mock import MagicMock


@pytest.fixture
def mock_docker_client():
    client = MagicMock()
    client.containers.get.return_value = MagicMock(
        status="running", name="test-container",
        attrs={"State": {"StartedAt": "2026-04-05T10:00:00Z"}},
    )
    return client


def test_get_container_status(mock_docker_client):
    from app.services.docker_manager import DockerManager
    dm = DockerManager(client=mock_docker_client, container_name="test-container")
    status = dm.get_container_status()
    assert status["status"] == "running"


def test_get_container_not_found(mock_docker_client):
    import docker.errors
    mock_docker_client.containers.get.side_effect = docker.errors.NotFound("nope")
    from app.services.docker_manager import DockerManager
    dm = DockerManager(client=mock_docker_client, container_name="test-container")
    status = dm.get_container_status()
    assert status["status"] == "not_found"


def test_exec_create_and_start(mock_docker_client):
    mock_docker_client.api.exec_create.return_value = {"Id": "exec-123"}
    mock_socket = MagicMock()
    mock_socket._sock = MagicMock()
    mock_docker_client.api.exec_start.return_value = mock_socket
    from app.services.docker_manager import DockerManager
    dm = DockerManager(client=mock_docker_client, container_name="test-container")
    exec_id, sock = dm.exec_create_and_start(cmd=["bash"], workdir="/workspace/my-repo")
    assert exec_id == "exec-123"
    mock_docker_client.api.exec_create.assert_called_once_with(
        "test-container", cmd=["bash"], tty=True, stdin=True, stdout=True, stderr=True,
        workdir="/workspace/my-repo",
    )


def test_exec_resize(mock_docker_client):
    from app.services.docker_manager import DockerManager
    dm = DockerManager(client=mock_docker_client, container_name="test-container")
    dm.exec_resize("exec-123", rows=40, cols=120)
    mock_docker_client.api.exec_resize.assert_called_once_with("exec-123", height=40, width=120)


def test_exec_inspect(mock_docker_client):
    mock_docker_client.api.exec_inspect.return_value = {"Running": False, "ExitCode": 0}
    from app.services.docker_manager import DockerManager
    dm = DockerManager(client=mock_docker_client, container_name="test-container")
    info = dm.exec_inspect("exec-123")
    assert info["Running"] is False
    assert info["ExitCode"] == 0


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
        workdir="/workspace",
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
