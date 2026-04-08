"""Config loader for config.yaml."""

import os
from pathlib import Path
from typing import Any

import yaml

_CONFIG_PATH = Path(
    os.environ.get("CONFIG_PATH", Path(__file__).parent.parent.parent / "config.yaml")
)
_cache: dict[str, Any] = {}

_REQUIRED_REPO_FIELDS = ("url", "description", "branch", "session_types")


def load_config(path: Path | None = None) -> dict:
    """Load, validate, and return config from a YAML file.

    Applies defaults (workdir, setup_commands) and validates required fields.
    """
    path = path or _CONFIG_PATH
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    if not raw or "base_image" not in raw:
        raise ValueError("config.yaml must contain 'base_image'")

    repos = raw.get("repos", {})
    if not repos:
        raise ValueError("config.yaml must contain at least one repo under 'repos'")

    for key, repo in repos.items():
        for field in _REQUIRED_REPO_FIELDS:
            if field not in repo or not repo[field]:
                raise ValueError(
                    f"Repo '{key}' is missing required field '{field}'"
                )

        repo.setdefault("workdir", f"/workspace/{key}")
        repo.setdefault("setup_commands", [])

    return raw


def get_config() -> dict:
    """Return the cached config, loading from disk on first call."""
    if "config" not in _cache:
        _cache["config"] = load_config()
    return _cache["config"]
