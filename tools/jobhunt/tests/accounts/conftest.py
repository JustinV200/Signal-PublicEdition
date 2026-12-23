"""Point the store and its key at a tmp folder: never the real .state or key."""

import pytest

from jobhunt_tool import paths
from jobhunt_tool.accounts import key


@pytest.fixture(autouse=True)
def account_paths(tmp_path, monkeypatch):
    """The store under tmp_path/state, the key under tmp_path/share, a made-up config.toml."""
    config = tmp_path / "config.toml"
    config.write_text(
        '[applicant]\naccount_email = "sam@example.com"\nbase_resume = "base.docx"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(paths, "CONFIG_PATH", config)
    monkeypatch.setattr(paths, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(key, "default_key_path", lambda: tmp_path / "share" / key.KEY_FILE_NAME)
    return tmp_path
