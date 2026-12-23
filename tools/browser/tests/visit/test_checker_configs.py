"""The checker configs are the checker's security policy: check them by matching.

Both the shipped examples and this checkout's own browser-checker-<site>.toml, where it has them.

Policy matches, not strings: a wildcard such as "*.edu" or "*.com" would pass a
string test but undo the block (checker-v2.md section 3.1, hard rules).
"""

import pytest

from browser_tool.config import TOOL_ROOT, load_settings
from browser_tool.policy import HostPolicy

CONFIGS = ("classroom", "moodle")


@pytest.fixture(params=[".example.toml", ".toml"], ids=["example", "own"], autouse=True)
def suffix(request, monkeypatch) -> None:
    """Run every check on the examples, then on this checkout's own configs."""
    ending = request.param
    if not (TOOL_ROOT / f"browser-checker-moodle{ending}").is_file():
        pytest.skip("this checkout has no configs of its own")
    monkeypatch.setitem(_SUFFIX, "now", ending)


_SUFFIX = {"now": ".example.toml"}


def _settings(name: str):
    return load_settings(TOOL_ROOT / f"browser-checker-{name}{_SUFFIX['now']}")


def _policy(name: str) -> HostPolicy:
    policy = _settings(name).policy
    return HostPolicy.from_strings(policy.allow, policy.deny, is_allow_all=policy.allow_all)


@pytest.mark.parametrize(
    ("config", "host"),
    [
        ("classroom", "www.google.com"),
        ("classroom", "x.google.com"),
        # No Google host at all, so no Moodle hop can sign in to Google.
        ("moodle", "accounts.google.com"),
        ("moodle", "www.google.com"),
        ("moodle", "classroom.google.com"),
    ],
)
def test_a_checker_config_denies_the_other_sites_hosts(config, host):
    assert not _policy(config).check_host(host).is_allowed


def test_the_classroom_config_names_the_school_and_allows_none_of_it():
    """Google's SAML hop for the school account must never reach SSO, and the launch's
    cookie clear and SSO check must cover the host the Moodle launch signs in on."""
    visit = _settings("classroom").visit
    assert visit.sso_host == _settings("moodle").visit.login_host
    assert visit.sso_host.endswith(f".{visit.school_domain}")
    for host in (visit.sso_host, visit.school_domain, f"login.{visit.school_domain}"):
        assert not _policy("classroom").check_host(host).is_allowed


@pytest.mark.parametrize("config", CONFIGS)
def test_a_checker_config_pins_its_launch(config):
    settings = _settings(config)
    assert settings.policy.allow_all is False
    assert settings.policy.deny == ()
    assert settings.browser.use_system_proxy is False
    assert settings.browser.profile_dir == ".profile-checker"
    # Only the Moodle launch has a fill path, and its login host is on its own allowlist.
    # Only the Classroom launch treats a host as a Google sign-in page.
    if config == "moodle":
        visit = settings.visit
        for host in (visit.login_host, *visit.login_from_hosts):
            assert _policy(config).check_host(host).is_allowed
        assert settings.visit.signin_hosts == ()
    else:
        assert settings.visit.login_host == ""
        assert settings.visit.signin_hosts == ("accounts.google.com",)
