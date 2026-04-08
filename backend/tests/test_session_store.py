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
