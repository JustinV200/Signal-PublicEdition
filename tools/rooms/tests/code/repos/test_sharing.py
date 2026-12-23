"""is_shared: the excluded-path security table and the rule combinations."""

import pytest

from signal_rooms.code.repos import LinkedRepo, RepoRules, is_shared


def _repo(**rules) -> LinkedRepo:
    return LinkedRepo("a" * 16, "/x", "https://h/x", "h/x", "origin", 1, RepoRules(**rules))


HIDDEN = (
    ".env",
    ".ENV",
    "config/.env.local",
    ".env.d/x",
    "a/secrets/b",
    "Secrets/x",
    "secrets./x",
    ".env ",
    "key.PEM",
    "certs/server.pem",
    "deploy.key",
    "id_rsa",
    "home/id_ed25519.pub",
    "x.pem:stream",
    "../x",
    "a/../b",
    "./a",
    "/etc/x",
    "C:/x",
    "a\\b",
    "a//b",
    "",
    "ENV~1",
    "SECRET~1/x",
    ".git/config",
    ".GIT./config",
)


@pytest.mark.parametrize(
    ("path", "shared"), [("src/app.py", True), *[(path, False) for path in HIDDEN]]
)
def test_excluded_paths_never_shared(path, shared):
    assert is_shared(_repo(), "main", path) is shared


@pytest.mark.parametrize(
    ("rules", "branch", "path", "shared"),
    [
        ({"exclude": ("*.log",)}, "main", "build/out.log", False),
        ({"exclude": ()}, "main", ".env", False),  # built-ins can't be removed
        ({"folders": ("src",)}, "main", "src/a.py", True),
        ({"folders": ("src",)}, "main", "docs/a.md", False),
        ({"folders": ("src",)}, "main", "srcx/a.py", False),
        ({"branches": ("feat/*",)}, "feat/x", "a.py", True),
        ({"branches": ("feat/*",)}, "main", "a.py", False),
        ({"branches": ("feat/*",)}, "", "a.py", False),
        ({"shared": False}, "main", "a.py", False),
        ({"branches": None}, "", "a.py", True),
        ({}, None, "a", False),
        ({}, "main", 3, False),
    ],
)
def test_rules_table(rules, branch, path, shared):
    assert is_shared(_repo(**rules), branch, path) is shared
