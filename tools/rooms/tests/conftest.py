"""Shared fixtures: each test gets its own state dir, rooms home and key store, never the real
ones."""

from collections.abc import Callable, Iterator
from pathlib import Path

import keyring
import pytest
from fakes.dm_world import DmWorld
from fakes.sync_cluster import ClusterFactory
from keyring.backends import fail

from signal_rooms.paths import ROOMS_HOME_ENV, STATE_DIR_ENV
from signal_rooms.secrets import key_file


@pytest.fixture
def state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A fresh state dir, set as SIGNAL_ROOMS_STATE_DIR for the test."""
    directory = tmp_path / "state"
    monkeypatch.setenv(STATE_DIR_ENV, str(directory))
    return directory


@pytest.fixture(autouse=True)
def no_real_keyring(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """A keyring that always fails and a temp key file, so no test reads or writes the real
    ones or opens a password prompt."""
    path = tmp_path_factory.mktemp("key") / key_file.KEY_FILE_NAME
    monkeypatch.setattr(key_file, "default_key_path", lambda: path)
    before = keyring.get_keyring()
    keyring.set_keyring(fail.Keyring())
    yield
    keyring.set_keyring(before)


@pytest.fixture(autouse=True)
def rooms_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point SIGNAL_ROOMS_HOME at a temp folder so no test touches the real ~/Signal Rooms."""
    home = tmp_path / "home"
    monkeypatch.setenv(ROOMS_HOME_ENV, str(home))
    return home


@pytest.fixture
def make_world(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Callable[..., DmWorld]]:
    """A factory for direct message tests: `make_world("ab", strangers="d")`."""
    # A short folder: a transfer part's path is long, and Windows stops at 260 characters.
    factory = ClusterFactory(tmp_path_factory.mktemp("w"))
    yield lambda names="ab", **kwargs: DmWorld(factory.make(names, **kwargs))
    factory.close()
