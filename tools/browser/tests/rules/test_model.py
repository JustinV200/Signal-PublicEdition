"""Rules validation: sites, origins and keys are checked and put in canonical form."""

import pytest

from browser_tool.rules import STRICT_RULES, RulesError, rules_from_json, rules_to_json


def _proposal(**changes: object) -> dict:
    return {**rules_to_json(STRICT_RULES), **changes}


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (["Example.COM"], ["example.com"]),
        (["*.github.com"], ["*.github.com"]),
        (["bücher.de"], ["xn--bcher-kva.de"]),
        (["a.com", "A.com", "b.com"], ["a.com", "b.com"]),
    ],
)
def test_host_patterns_are_normalised(given: list[str], expected: list[str]) -> None:
    assert rules_from_json(_proposal(allow=given)).allow == tuple(expected)


@pytest.mark.parametrize(
    "bad", ["https://x.com", "**.x.com", "x.com/a", "x.com:443", "*.", "", "a b.com"]
)
def test_bad_host_patterns_are_refused(bad: str) -> None:
    with pytest.raises(RulesError) as raised:
        rules_from_json(_proposal(deny=[bad]))
    assert "deny" in raised.value.errors


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("https://Chat.Example.com/", "https://chat.example.com"),
        ("http://localhost:3000", "http://localhost:3000"),
    ],
)
def test_origins_are_canonical(given: str, expected: str) -> None:
    assert rules_from_json(_proposal(no_confirm_origins=[given])).no_confirm_origins == (expected,)


@pytest.mark.parametrize(
    "bad", ["ftp://x.com", "https://x.com/path", "https://u@x.com", "https://x.com?q", "x.com"]
)
def test_bad_origins_are_refused(bad: str) -> None:
    with pytest.raises(RulesError) as raised:
        rules_from_json(_proposal(no_confirm_origins=[bad]))
    assert "no_confirm_origins" in raised.value.errors


@pytest.mark.parametrize(
    "data",
    [
        {**rules_to_json(STRICT_RULES), "allow_secret_fields": True},
        {key: value for key, value in rules_to_json(STRICT_RULES).items() if key != "allow"},
        _proposal(confirm_timeout_s=True),
        _proposal(confirm_timeout_s=5),
        _proposal(always_confirm=["buy"]),
        _proposal(patterns=["(a+)+"]),
        "not an object",
    ],
)
def test_unknown_missing_or_bad_values_are_refused(data: object) -> None:
    with pytest.raises(RulesError):
        rules_from_json(data)
