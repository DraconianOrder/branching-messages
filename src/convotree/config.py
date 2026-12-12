"""config.toml: where the conversation repo is and who is who."""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[2]  # the app repo (src/convotree/ -> repo)


class ConfigError(Exception):
    pass


@dataclass
class Config:
    repo_path: Path
    me: str
    them: str
    dormant_weeks: int = 8
    fanout_cap: int = 2
    port: int = 8765
    path: Path | None = None


def find_config(explicit: str | None = None) -> Path:
    candidates = []
    if explicit:
        if not Path(explicit).is_file():
            raise ConfigError(f"No config file at {Path(explicit).resolve()}.")
        return Path(explicit)
    if os.environ.get("CONVOTREE_CONFIG"):
        candidates.append(Path(os.environ["CONVOTREE_CONFIG"]))
    candidates += [Path.cwd() / "config.toml", APP_ROOT / "config.toml"]
    for c in candidates:
        if c.is_file():
            return c
    raise ConfigError(
        "No config.toml found.\n"
        f"  Copy {APP_ROOT / 'config.example.toml'} to {APP_ROOT / 'config.toml'}\n"
        "  and set repo_path, me and them in it."
    )


def load_config(explicit: str | None = None) -> Config:
    path = find_config(explicit)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path} isn't valid TOML: {e}") from e
    missing = [k for k in ("repo_path", "me", "them") if not data.get(k)]
    if missing:
        raise ConfigError(f"{path} is missing: {', '.join(missing)}")
    me, them = str(data["me"]).strip().lower(), str(data["them"]).strip().lower()
    for label, v in (("me", me), ("them", them)):
        if not re.fullmatch(r"[a-z]{2}", v):
            raise ConfigError(f"{path}: {label} = {v!r} should be two lowercase letters, as in your node ids")
    if me == them:
        raise ConfigError(f"{path}: me and them are both {me!r}")
    repo = Path(os.path.expanduser(str(data["repo_path"])))
    if not repo.is_absolute():
        repo = (path.parent / repo).resolve()
    try:
        cfg = Config(
            repo_path=repo,
            me=me,
            them=them,
            dormant_weeks=int(data.get("dormant_weeks", 8)),
            fanout_cap=int(data.get("fanout_cap", 2)),
            port=int(data.get("port", 8765)),
            path=path,
        )
    except (TypeError, ValueError) as e:
        raise ConfigError(f"{path}: {e}") from e
    return cfg
