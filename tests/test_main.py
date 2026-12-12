import builtins

import pytest
from conftest import FIXTURE

from convotree.__main__ import first_run_setup
from convotree.config import ConfigError, load_config


def test_first_run_setup_writes_a_loadable_config(tmp_path, monkeypatch):
    answers = iter(["/definitely/not/here", str(FIXTURE), "AA", "aa", "aa", "bb"])
    monkeypatch.setattr(builtins, "input", lambda prompt="": next(answers))
    target = tmp_path / "config.toml"
    first_run_setup(target)
    cfg = load_config(str(target))
    assert cfg.repo_path == FIXTURE.resolve() and cfg.me == "aa" and cfg.them == "bb"


def test_config_errors_are_friendly(tmp_path):
    with pytest.raises(ConfigError, match="No config file at"):
        load_config(str(tmp_path / "missing.toml"))
    bad = tmp_path / "config.toml"
    bad.write_text('repo_path = "x"\nme = "Alice"\nthem = "bb"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="two lowercase letters"):
        load_config(str(bad))
    bad.write_text('me = "aa"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="missing: repo_path, them"):
        load_config(str(bad))


def test_windows_style_paths(tmp_path):
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(f"repo_path = '{FIXTURE}'\nme = 'aa'\nthem = 'bb'\n", encoding="utf-8")
    assert load_config(str(cfg_path)).repo_path == FIXTURE
