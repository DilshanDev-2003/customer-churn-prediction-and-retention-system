"""Shared test setup."""

import logging
import os
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

from churn_retention.logging_setup import reset_logging
from churn_retention.settings import get_settings

REAL_CONFIG_DIR = Path(__file__).resolve().parent.parent / "configs"

# A function that changes the data of a YAML file. Used by `edit_yaml`.
YamlChange = Callable[[dict[str, Any]], None]


@pytest.fixture(scope="session")
def repo_config_dir() -> Path:
    """The real configs/ folder of the project. Fail loudly if it is missing."""
    assert REAL_CONFIG_DIR.is_dir(), f"configs folder not found: {REAL_CONFIG_DIR}"
    return REAL_CONFIG_DIR


@pytest.fixture
def tmp_config_dir(tmp_path: Path, repo_config_dir: Path) -> Path:
    """A copy of the real configs in a temp folder. A test can break the copy safely."""
    copy = tmp_path / "configs"
    shutil.copytree(repo_config_dir, copy)
    return copy


@pytest.fixture
def edit_yaml() -> Callable[[Path, YamlChange], None]:
    """Give tests a way to change a YAML file as data, not as text.

    Editing text is risky: PyYAML silently keeps the last of two equal keys.
    """

    def edit(path: Path, change: YamlChange) -> None:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    return edit


@pytest.fixture(autouse=True)
def clean_churn_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove CHURN_* variables, so the shell of the developer cannot change test results."""
    for name in list(os.environ):
        if name.startswith("CHURN_"):
            monkeypatch.delenv(name)


@pytest.fixture(autouse=True)
def clear_settings_cache() -> Iterator[None]:
    """get_settings() is cached. Clear it before and after every test."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    """Remove our log handler and restore the log level after every test."""
    root = logging.getLogger()
    old_level = root.level
    yield
    reset_logging()
    root.setLevel(old_level)
