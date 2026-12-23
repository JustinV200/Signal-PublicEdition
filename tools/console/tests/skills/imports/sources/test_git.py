"""Git import: https only, a hardened clone argv, links and submodules refused (fake git)."""

import dataclasses
import os
import shutil
import subprocess
import sys

import pytest
from fakes.skill_imports import write_skill

from signal_console.skills.imports import ImportRefused, ImportRequest, import_git
from signal_console.skills.imports.sources import check_url, run_git

URL = "https://github.com/example/from-git.git"


@pytest.mark.parametrize(
    ("url", "is_allowed"),
    [
        (URL, True),
        ("https://example.com/skills/demo", True),
        ("http://example.com/demo.git", False),
        ("ssh://git@github.com/example/demo.git", False),
        ("git@github.com:example/demo.git", False),
        ("git://github.com/example/demo.git", False),
        ("file:///C:/Users/me/repo", False),
        ("ext::sh -c touch% /tmp/pwned", False),
        ("ext::https://github.com/example/demo.git", False),
        ("file::/tmp/repo", False),
        ("HTTPS://example.com/demo.git", False),
        ("-https://example.com/demo.git", False),
        ("https://user:token@example.com/demo.git", False),
        ("https://example.com/demo.git\n--upload-pack=x", False),
        ("https:///no-host", False),
    ],
)
def test_only_plain_https_urls_pass(url, is_allowed):
    if is_allowed:
        assert check_url(url) == url
    else:
        with pytest.raises(ImportRefused):
            check_url(url)


async def test_git_import_clones_hardened_and_lands_in_quarantine(env):
    summary = await import_git(env.context(), URL, ImportRequest())

    clone_argv, clone_env = env.git_calls[0]
    flags = clone_argv[: clone_argv.index("clone")]
    # Written out here (not read from git.py), so dropping any setting fails the test.
    hardening = (
        "protocol.allow=never",
        "protocol.https.allow=always",
        f"core.hooksPath={os.devnull}",
        "core.symlinks=false",
        "core.longpaths=false",
        "submodule.recurse=false",
        "filter.lfs.smudge=",
        "filter.lfs.process=",
        "filter.lfs.required=false",
        "credential.helper=",
    )
    assert [(flags[i], flags[i + 1]) for i in range(1, len(flags), 2)] == [
        ("-c", setting) for setting in hardening
    ]
    assert {"--depth", "--no-recurse-submodules"} <= set(clone_argv)
    assert clone_argv[-3:-1] == ["--", URL]  # the URL can't be read as an option
    no_prompts = {
        "GIT_TERMINAL_PROMPT": "0",
        "GCM_INTERACTIVE": "never",
        "GIT_LFS_SKIP_SMUDGE": "1",
    }
    assert no_prompts.items() <= clone_env.items()
    assert summary["name"] == "from-git"
    assert summary["source"] == f"git {URL}"
    assert env.context().pending.names() == ["from-git"]
    # The clone's work folder is gone; only the quarantined copy (no .git) remains.
    assert sorted(p.name for p in (env.tmp / "pending").iterdir()) == ["from-git"]
    assert not (env.tmp / "pending" / "from-git" / "skill" / ".git").exists()


@pytest.mark.parametrize("mode", ["120000", "160000"])  # a symlink, a submodule
async def test_git_import_refuses_links_from_the_index(env, mode):
    env.git_reply["ls"] = f"100644 aaa 0\tSKILL.md\0{mode} bbb 0\tdocs\0"

    with pytest.raises(ImportRefused, match="docs"):
        await import_git(env.context(), URL, ImportRequest())

    assert list((env.tmp / "pending").iterdir()) == []


def test_git_output_is_read_as_utf8():
    # What `git ls-files` prints for a name outside the console's code page.
    name = "\u00cdndice \U0001f40d.md"
    code = f"import sys; sys.stdout.buffer.write({ascii(name)}.encode('utf-8'))"

    assert run_git([sys.executable, "-c", code], {}).stdout == name


async def test_a_clone_failure_is_not_judged_by_the_repos_name(env):
    url = "https://example.com/authentication-not-found.git"
    env.git_reply["error"] = f"fatal: unable to access '{url}/': Connection was reset"

    with pytest.raises(ImportRefused, match="couldn't clone it"):
        await import_git(env.context(), url, ImportRequest())


def _git(folder, *args):
    identity = ["-c", "user.name=t", "-c", "user.email=t@t"]
    return subprocess.run(["git", *identity, *args], cwd=folder, check=True, capture_output=True)


def _repo_with_a_long_name(folder):
    """A local repo holding a name too long to check out here, added to the index alone."""
    write_skill(folder, "demo")
    _git(folder, "init", "-q")
    _git(folder, "add", "-A")
    blob = _git(folder, "hash-object", "-w", "SKILL.md").stdout.decode().strip()
    _git(folder, "update-index", "--add", "--cacheinfo", f"100644,{blob},{'a' * 200}.md")
    _git(folder, "commit", "-qm", "x")
    return folder


@pytest.mark.skipif(os.name != "nt" or not shutil.which("git"), reason="Windows path limits")
async def test_the_users_long_path_setting_leaves_nothing_behind(env, monkeypatch):
    repo = _repo_with_a_long_name(env.tmp / "repo-with-a-long-name")
    config = env.tmp / "gitconfig"
    config.write_text("[core]\n\tlongpaths = true\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))

    def clone_the_local_repo(argv, extra_env):
        """run_git itself, with only the URL swapped and local files allowed."""
        if "clone" in argv:
            at = argv.index("clone")
            argv = [*argv[:at], "-c", "protocol.file.allow=always", *argv[at:]]
            argv[argv.index("--") + 1] = repo.as_uri()
        return run_git(argv, extra_env)

    context = dataclasses.replace(env.context(), run_git=clone_the_local_repo)

    with pytest.raises(ImportRefused, match="too long"):
        await import_git(context, URL, ImportRequest())

    assert list((env.tmp / "pending").iterdir()) == []
