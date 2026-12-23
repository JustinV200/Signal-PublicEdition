"""The seven editable browser rules as one immutable value, and how they convert.

Rules is what the Browser page edits, what the approved-rules record stores and
what the diff compares. Everything else in a config file is out of its reach.
"""

import dataclasses
import hashlib
import json
from dataclasses import dataclass
from typing import Any

from browser_tool.config import ALL_CATEGORIES, Settings, patterns_problem
from browser_tool.policy import parse_host_pattern
from browser_tool.rules import validate

RULE_KEYS = (
    "allow",
    "deny",
    "allow_all",
    "always_confirm",
    "patterns",
    "confirm_timeout_s",
    "no_confirm_origins",
)
DEFAULT_TIMEOUT_S = 120


@dataclass(frozen=True)
class Rules:
    """Site access ([policy]) and ask rules ([gates]) in canonical form."""

    allow: tuple[str, ...]
    deny: tuple[str, ...]
    allow_all: bool
    always_confirm: tuple[str, ...]
    patterns: tuple[str, ...]
    confirm_timeout_s: int
    no_confirm_origins: tuple[str, ...]


# The strictest rules: nothing allowed, every ask on. Stands in for an unreadable record.
STRICT_RULES = Rules((), (), False, ALL_CATEGORIES, (), DEFAULT_TIMEOUT_S, ())


class RulesError(ValueError):
    """A proposal failed validation; `errors` maps a field (or "rules") to words."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("; ".join(f"{key}: {words}" for key, words in errors.items()))
        self.errors = errors


def rules_from_json(data: object) -> Rules:
    """Validate and canonicalise a proposal.

    Args:
        data: The decoded JSON (exactly the seven RULE_KEYS).

    Returns:
        The canonical Rules.

    Raises:
        RulesError: Unknown or missing keys (key "rules"), or the first problem per field.
    """
    if not isinstance(data, dict):
        raise RulesError({"rules": "must be an object"})
    unknown = sorted(set(data) - set(RULE_KEYS))
    if unknown:
        raise RulesError({"rules": f"unknown key {', '.join(unknown)}"})
    missing = [key for key in RULE_KEYS if key not in data]
    if missing:
        raise RulesError({"rules": f"missing key {', '.join(missing)}"})
    errors: dict[str, str] = {}
    values: dict[str, Any] = {}
    for key in RULE_KEYS:
        values[key], problem = _field(key, data[key])
        if problem:
            errors[key] = problem
    if errors:
        raise RulesError(errors)
    return Rules(**values)


def _field(key: str, value: object) -> tuple[Any, str | None]:
    """One field's (canonical value, problem)."""
    if key == "allow_all":
        return value, None if isinstance(value, bool) else "must be true or false"
    if key == "confirm_timeout_s":
        return value, validate.timeout_problem(value)
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        return (), "must be a list of text"
    if key in ("allow", "deny"):
        return validate.host_list_problem(value)
    if key == "no_confirm_origins":
        return validate.origin_list_problem(value)
    if key == "always_confirm":
        return validate.category_problem(value)
    unique = tuple(dict.fromkeys(value))
    return unique, patterns_problem(unique)


def _lenient_host(text: str) -> str:
    try:
        return str(parse_host_pattern(text))
    except ValueError:
        return text


def _lenient_origin(text: str) -> str:
    try:
        return validate.canonical_origin(text)
    except ValueError:
        return text


def rules_from_settings(settings: Settings) -> Rules:
    """The canonical Rules of a loaded file; bad entries stay raw (callers refuse them)."""
    gates, policy = settings.gates, settings.policy
    return Rules(
        allow=tuple(dict.fromkeys(_lenient_host(text) for text in policy.allow)),
        deny=tuple(dict.fromkeys(_lenient_host(text) for text in policy.deny)),
        allow_all=policy.allow_all,
        always_confirm=tuple(name for name in ALL_CATEGORIES if name in gates.always_confirm),
        patterns=tuple(dict.fromkeys(gates.patterns)),
        confirm_timeout_s=round(gates.confirm_timeout_s),
        no_confirm_origins=tuple(
            dict.fromkeys(_lenient_origin(text) for text in gates.no_confirm_origins)
        ),
    )


def rules_to_json(rules: Rules) -> dict[str, Any]:
    """The rules as the JSON object of the CLI and HTTP shapes (lists, not tuples)."""
    values = dataclasses.asdict(rules)
    return {key: list(v) if isinstance(v, tuple) else v for key, v in values.items()}


def rules_hash(rules: Rules) -> str:
    """sha256 of the canonical JSON: what the page read, checked again on apply."""
    text = json.dumps(rules_to_json(rules), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def with_rules(settings: Settings, rules: Rules) -> Settings:
    """`settings` with only the seven rule keys replaced (allow_secret_fields etc. kept)."""
    policy = dataclasses.replace(
        settings.policy, allow=rules.allow, deny=rules.deny, allow_all=rules.allow_all
    )
    gates = dataclasses.replace(
        settings.gates,
        always_confirm=rules.always_confirm,
        patterns=rules.patterns,
        confirm_timeout_s=float(rules.confirm_timeout_s),
        no_confirm_origins=rules.no_confirm_origins,
    )
    return dataclasses.replace(settings, policy=policy, gates=gates)
