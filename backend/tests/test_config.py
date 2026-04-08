import pytest
from pathlib import Path


def _write_config(tmp_path, content):
    p = tmp_path / "config.yaml"
    p.write_text(content)
    return p


def test_load_valid_config(tmp_path):
    from app.config import load_config

    p = _write_config(tmp_path, """
base_image: test-image:latest

repos:
  my-repo:
    url: git@gitlab.com:group/my-repo.git
    description: Test repo
    branch: main
    session_types:
      claude:
        command: ["claude", "--dangerously-skip-permissions"]
        description: Claude session
      bash:
        command: ["bash"]
        description: Shell session
    setup_commands: []
""")
    config = load_config(p)
    assert config["base_image"] == "test-image:latest"
    assert "my-repo" in config["repos"]
    repo = config["repos"]["my-repo"]
    assert repo["url"] == "git@gitlab.com:group/my-repo.git"
    assert repo["branch"] == "main"
    assert "claude" in repo["session_types"]
    assert repo["session_types"]["claude"]["command"] == ["claude", "--dangerously-skip-permissions"]
    assert repo["workdir"] == "/workspace/my-repo"


def test_load_config_with_explicit_workdir(tmp_path):
    from app.config import load_config

    p = _write_config(tmp_path, """
base_image: test-image:latest

repos:
  my-repo:
    url: git@gitlab.com:group/my-repo.git
    description: Test repo
    branch: main
    workdir: /custom/path
    session_types:
      bash:
        command: ["bash"]
        description: Shell
""")
    config = load_config(p)
    assert config["repos"]["my-repo"]["workdir"] == "/custom/path"


def test_load_config_missing_base_image(tmp_path):
    from app.config import load_config

    p = _write_config(tmp_path, """
repos:
  my-repo:
    url: git@gitlab.com:group/my-repo.git
    description: Test
    branch: main
    session_types:
      bash:
        command: ["bash"]
        description: Shell
""")
    with pytest.raises(ValueError, match="base_image"):
        load_config(p)


def test_load_config_missing_required_repo_fields(tmp_path):
    from app.config import load_config

    p = _write_config(tmp_path, """
base_image: test:latest

repos:
  bad-repo:
    description: Missing url and branch
""")
    with pytest.raises(ValueError, match="url"):
        load_config(p)


def test_load_config_missing_session_types(tmp_path):
    from app.config import load_config

    p = _write_config(tmp_path, """
base_image: test:latest

repos:
  bad-repo:
    url: git@gitlab.com:group/repo.git
    description: Missing session types
    branch: main
""")
    with pytest.raises(ValueError, match="session_types"):
        load_config(p)


def test_load_config_empty_session_types(tmp_path):
    from app.config import load_config

    p = _write_config(tmp_path, """
base_image: test:latest

repos:
  bad-repo:
    url: git@gitlab.com:group/repo.git
    description: Empty session types
    branch: main
    session_types: {}
""")
    with pytest.raises(ValueError, match="session_types"):
        load_config(p)


def test_load_config_file_not_found():
    from app.config import load_config

    with pytest.raises(FileNotFoundError):
        load_config(Path("/nonexistent/config.yaml"))


def test_get_config_returns_cached():
    from app.config import get_config, _cache
    _cache.clear()
    config = get_config()
    assert config is get_config()
