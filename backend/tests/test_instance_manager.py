import pytest
from unittest.mock import MagicMock, patch


@pytest.fixture
def mock_docker_client():
    client = MagicMock()
    container = MagicMock()
    container.name = "spine-web-myproject-a1b2c3"
    container.id = "sha256:abc123"
    container.status = "running"
    container.attrs = {"State": {"StartedAt": "2026-04-05T10:00:00Z"}}
    client.containers.run.return_value = container
    return client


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
            }
        },
    }


def test_create_instance(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    instance = mgr.create_instance("myproject", "core-utils")
    assert instance["display_name"] == "myproject"
    assert instance["repo"] == "core-utils"
    assert instance["container_name"].startswith("spine-web-myproject-")
    assert instance["status"] == "running"
    mock_docker_client.containers.run.assert_called_once()
    call_kwargs = mock_docker_client.containers.run.call_args
    assert call_kwargs.kwargs["image"] == "test-base:latest"
    assert call_kwargs.kwargs["labels"]["spine-web.repo"] == "core-utils"


def test_create_instance_invalid_repo(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    with pytest.raises(ValueError, match="not found in config"):
        mgr.create_instance("myproject", "nonexistent-repo")


def test_create_instance_forwards_env(mock_docker_client, sample_config, monkeypatch):
    monkeypatch.setenv("GITLAB_TOKEN", "test-token")
    from app.services.instance_manager import InstanceManager
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    mgr.create_instance("myproject", "core-utils")
    call_kwargs = mock_docker_client.containers.run.call_args
    env = call_kwargs.kwargs["environment"]
    assert env["GITLAB_TOKEN"] == "test-token"
    assert "PATH" not in env


def test_create_instance_unique_names(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    i1 = mgr.create_instance("myproject", "core-utils")
    i2 = mgr.create_instance("myproject", "core-utils")
    assert i1["container_name"] != i2["container_name"]


def test_delete_instance(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    instance = mgr.create_instance("myproject", "core-utils")
    container_name = instance["container_name"]
    mgr.delete_instance(container_name)
    assert mgr.get_instance(container_name) is None


def test_delete_instance_not_found(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    with pytest.raises(KeyError):
        mgr.delete_instance("nonexistent")


def test_list_instances(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    mgr.create_instance("proj-a", "core-utils")
    mgr.create_instance("proj-b", "core-utils")
    assert len(mgr.list_instances()) == 2


def test_get_repo_for_instance(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    instance = mgr.create_instance("myproject", "core-utils")
    assert mgr.get_repo_key(instance["container_name"]) == "core-utils"


def test_discover_labeled_containers(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    container = MagicMock()
    container.name = "spine-web-discovered-f1e2d3"
    container.id = "sha256:discovered"
    container.status = "running"
    container.labels = {
        "spine-web.instance": "true",
        "spine-web.display_name": "discovered",
        "spine-web.repo": "core-utils",
    }
    container.attrs = {"State": {"StartedAt": "2026-04-05T10:00:00Z"}}
    mock_docker_client.containers.list.return_value = [container]
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    mgr.discover()
    instances = mgr.list_instances()
    assert len(instances) == 1
    assert instances[0]["repo"] == "core-utils"


def test_discover_ignores_unlabeled(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    container = MagicMock()
    container.name = "random-container"
    container.labels = {}
    container.attrs = {"State": {"StartedAt": "2026-04-05T10:00:00Z"}}
    mock_docker_client.containers.list.return_value = [container]
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    mgr.discover()
    assert len(mgr.list_instances()) == 0


def test_start_code_server(mock_docker_client, sample_config):
    from app.services.instance_manager import InstanceManager
    mgr = InstanceManager(client=mock_docker_client, config=sample_config)
    instance = mgr.create_instance("myproject", "core-utils")
    container_name = instance["container_name"]
    container = mock_docker_client.containers.get.return_value
    container.exec_run.return_value = (0, b"")
    mgr.start_code_server(container_name)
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
