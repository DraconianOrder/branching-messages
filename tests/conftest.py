import datetime as dt
import shutil
from pathlib import Path

import pytest

from convotree.core.repo import RepoReader
from convotree.core.tree import Conversation, Settings

FIXTURE = Path(__file__).parent / "fixtures" / "sample-repo"
TODAY = dt.date(2026, 12, 12)


@pytest.fixture
def settings() -> Settings:
    return Settings(me="aa", them="bb", dormant_weeks=8, fanout_cap=2)


@pytest.fixture
def conv(settings) -> Conversation:
    snap = RepoReader(FIXTURE, settings.people).snapshot()
    return Conversation(snap, settings, TODAY)


@pytest.fixture
def repo_copy(tmp_path) -> Path:
    """A writable copy of the fixture repo."""
    dest = tmp_path / "repo"
    shutil.copytree(FIXTURE, dest)
    return dest


def load(path: Path, settings: Settings, today: dt.date = TODAY) -> Conversation:
    return Conversation(RepoReader(path, settings.people).snapshot(), settings, today)
