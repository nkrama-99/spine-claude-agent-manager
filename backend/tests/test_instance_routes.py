from unittest.mock import MagicMock

INST = "spine-web-myproject-a1b2c3"


def test_list_repos(client):
    resp = client.get("/api/repos")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["key"] == "core-utils"
    assert "claude" in data[0]["session_types"]


def test_create_instance(client, mock_instance_manager):
    resp = client.post("/api/instances", json={"name": "myproject", "repo": "core-utils"})
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "myproject"
    assert data["repo"] == "core-utils"
    mock_instance_manager.create_instance.assert_called_once_with("myproject", "core-utils")


def test_create_instance_invalid_name(client):
    resp = client.post("/api/instances", json={"name": "", "repo": "core-utils"})
    assert resp.status_code == 422


def test_list_instances(client):
    resp = client.get("/api/instances")
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_get_instance(client):
    resp = client.get(f"/api/instances/{INST}")
    assert resp.status_code == 200
    assert resp.json()["name"] == "myproject"


def test_get_instance_not_found(client, mock_instance_manager):
    mock_instance_manager.get_instance.return_value = None
    resp = client.get("/api/instances/nonexistent")
    assert resp.status_code == 404


def test_delete_instance(client, mock_instance_manager):
    resp = client.delete(f"/api/instances/{INST}")
    assert resp.status_code == 204


def test_delete_instance_not_found(client, mock_instance_manager):
    mock_instance_manager.delete_instance.side_effect = KeyError("not found")
    resp = client.delete("/api/instances/nonexistent")
    assert resp.status_code == 404


def test_create_session(client, mock_instance_manager):
    resp = client.post(f"/api/instances/{INST}/sessions", json={"session_type": "bash"})
    assert resp.status_code == 201
    data = resp.json()
    assert data["session_type"] == "bash"
    assert data["status"] == "running"


def test_create_session_with_prompt(client, mock_instance_manager):
    resp = client.post(f"/api/instances/{INST}/sessions", json={"session_type": "claude", "prompt": "fix auth"})
    assert resp.status_code == 201
    dm = mock_instance_manager.get_docker_manager.return_value
    dm.exec_create_and_start.assert_called_with(
        cmd=["claude", "--dangerously-skip-permissions", "-p", "fix auth"],
        workdir="/workspace/core-utils",
    )


def test_create_session_invalid_type(client, mock_instance_manager):
    resp = client.post(f"/api/instances/{INST}/sessions", json={"session_type": "nonexistent"})
    assert resp.status_code == 400


def test_create_session_instance_not_found(client, mock_instance_manager):
    mock_instance_manager.get_instance.return_value = None
    resp = client.post("/api/instances/nonexistent/sessions", json={"session_type": "bash"})
    assert resp.status_code == 404


def test_list_sessions(client, mock_instance_manager):
    client.post(f"/api/instances/{INST}/sessions", json={"session_type": "bash"})
    resp = client.get(f"/api/instances/{INST}/sessions")
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_get_session_output(client, mock_instance_manager):
    create_resp = client.post(f"/api/instances/{INST}/sessions", json={"session_type": "bash"})
    session_id = create_resp.json()["id"]
    dm = mock_instance_manager.get_docker_manager.return_value
    dm.read_file.return_value = b"hello world"
    resp = client.get(f"/api/instances/{INST}/sessions/{session_id}/output")
    assert resp.status_code == 200
    assert resp.json()["output"] == "hello world"


def test_delete_session(client, mock_instance_manager):
    create_resp = client.post(f"/api/instances/{INST}/sessions", json={"session_type": "bash"})
    session_id = create_resp.json()["id"]
    resp = client.delete(f"/api/instances/{INST}/sessions/{session_id}")
    assert resp.status_code == 204


def test_resize_session(client, mock_instance_manager):
    create_resp = client.post(f"/api/instances/{INST}/sessions", json={"session_type": "bash"})
    session_id = create_resp.json()["id"]
    resp = client.post(f"/api/instances/{INST}/sessions/{session_id}/resize", json={"cols": 120, "rows": 40})
    assert resp.status_code == 204


def test_kill_session(client, mock_instance_manager):
    create_resp = client.post(f"/api/instances/{INST}/sessions", json={"session_type": "bash"})
    session_id = create_resp.json()["id"]
    resp = client.post(f"/api/instances/{INST}/sessions/{session_id}/kill")
    assert resp.status_code == 200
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
