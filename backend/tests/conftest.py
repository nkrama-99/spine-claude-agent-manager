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
