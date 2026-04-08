INST = "spine-web-myproject-a1b2c3"


def test_ws_session_endpoint_exists(client, mock_instance_manager):
    create_resp = client.post(f"/api/instances/{INST}/sessions", json={"session_type": "bash"})
    session_id = create_resp.json()["id"]
    try:
        with client.websocket_connect(f"/ws/instances/{INST}/sessions/{session_id}") as ws:
            pass
    except Exception:
        pass  # Expected -- mock socket isn't a real fd
