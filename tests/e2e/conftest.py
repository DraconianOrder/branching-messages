"""End-to-end fixtures: a temporary git copy of the sample repo (with a bare
"remote" to push to) and the app served from a background thread.

Never point these at a real conversation repo.
"""

import datetime as dt
import socket
import threading
import time
from pathlib import Path

import pytest
import uvicorn

from convotree.config import Config
from convotree.server.app import create_app

from gitutil import make_git_repo

FIXTURE = Path(__file__).parents[1] / "fixtures" / "sample-repo"
TODAY = dt.date(2026, 12, 12)
SHOTS = Path(__file__).parents[2] / "screenshots"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    def __init__(self, repo: Path):
        self.repo = repo
        self.port = _free_port()
        cfg = Config(repo_path=repo, me="aa", them="bb", dormant_weeks=8, fanout_cap=2, port=self.port)
        self.app = create_app(cfg, today=TODAY)
        self.server = uvicorn.Server(uvicorn.Config(self.app, host="127.0.0.1", port=self.port, log_level="warning"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def __enter__(self):
        self.thread.start()
        for _ in range(100):
            if self.server.started:
                return self
            time.sleep(0.05)
        raise RuntimeError("server didn't start")

    def __exit__(self, *exc):
        self.server.should_exit = True
        self.thread.join(timeout=5)


@pytest.fixture
def git_repo(tmp_path):
    return make_git_repo(tmp_path)


@pytest.fixture
def server(git_repo):
    work, _remote = git_repo
    with Server(work) as s:
        yield s


@pytest.fixture
def shots():
    SHOTS.mkdir(exist_ok=True)
    return SHOTS


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "viewport": {"width": 1280, "height": 900}, "device_scale_factor": 1}


def _chromium_installed() -> bool:
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            return Path(p.chromium.executable_path).exists()
    except Exception:  # noqa: BLE001
        return False


def pytest_collection_modifyitems(config, items):
    if not any("e2e" in str(i.fspath) for i in items):
        return
    if _chromium_installed():
        return
    skip = pytest.mark.skip(reason="Playwright's Chromium isn't installed: uv run playwright install chromium")
    for item in items:
        if "e2e" in str(item.fspath):
            item.add_marker(skip)
