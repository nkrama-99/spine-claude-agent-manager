import pytest
from datetime import datetime, timezone


def test_instance_create_valid():
    from app.models import InstanceCreate
    req = InstanceCreate(name="my-project", repo="core-utils")
    assert req.name == "my-project"
    assert req.repo == "core-utils"


def test_instance_create_invalid_name():
    from app.models import InstanceCreate
    with pytest.raises(ValueError):
        InstanceCreate(name="", repo="core-utils")


def test_instance_create_missing_repo():
    from app.models import InstanceCreate
    with pytest.raises(ValueError):
        InstanceCreate(name="my-project", repo="")


def test_session_create_valid():
    from app.models import SessionCreate
    req = SessionCreate(session_type="claude")
    assert req.session_type == "claude"
    assert req.prompt is None


def test_session_create_with_prompt():
    from app.models import SessionCreate
    req = SessionCreate(session_type="bash", prompt="fix the bug")
    assert req.session_type == "bash"
    assert req.prompt == "fix the bug"


def test_session_response_serialization():
    from app.models import SessionResponse
    now = datetime.now(timezone.utc)
    resp = SessionResponse(id="abc-123", session_type="claude", status="running", created_at=now)
    assert resp.id == "abc-123"
    assert resp.session_type == "claude"


def test_instance_response():
    from app.models import InstanceResponse
    resp = InstanceResponse(name="my-proj", container_name="spine-web-my-proj-a1b2c3", status="running", repo="core-utils")
    assert resp.repo == "core-utils"


def test_resize_request_valid():
    from app.models import ResizeRequest
    req = ResizeRequest(cols=120, rows=40)
    assert req.cols == 120


def test_resize_request_zero():
    from app.models import ResizeRequest
    with pytest.raises(ValueError):
        ResizeRequest(cols=0, rows=0)


def test_repo_response():
    from app.models import RepoResponse, SessionTypeInfo
    resp = RepoResponse(
        key="core-utils",
        url="git@gitlab.com:group/core-utils.git",
        description="Shared utils",
        branch="dev",
        session_types={
            "claude": SessionTypeInfo(
                command=["claude", "--dangerously-skip-permissions"],
                description="Claude session",
            )
        },
    )
    assert resp.key == "core-utils"
    assert resp.session_types["claude"].command == ["claude", "--dangerously-skip-permissions"]


def test_instance_response_with_vscode():
    from app.models import InstanceResponse
    resp = InstanceResponse(
        name="myproject", container_name="spine-web-myproject-a1b2c3",
        status="running", repo="core-utils", vscode_status="running",
        container_ip="172.17.0.5",
    )
    assert resp.vscode_status == "running"
    assert resp.container_ip == "172.17.0.5"


def test_instance_response_defaults():
    from app.models import InstanceResponse
    resp = InstanceResponse(
        name="myproject", container_name="spine-web-myproject-a1b2c3",
        status="running", repo="core-utils",
    )
    assert resp.vscode_status is None
    assert resp.container_ip is None
