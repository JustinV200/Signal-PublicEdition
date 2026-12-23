"""Rewrite only the seven rule keys of a config file's text and prove nothing else moved.

Text-level on purpose: a changed key's value is replaced in place (inline comments
stay), a missing key is added at the end of its section, a missing section at the end
of the file. The result is re-parsed and refused unless the seven keys read back as the
proposal and every other key and section is unchanged. No new TOML library.
"""

import json
import tomllib
from typing import Any

from browser_tool.config import ConfigError, settings_from_dict
from browser_tool.policy import HostPolicy
from browser_tool.rules import RULE_KEYS, Rules, rules_from_settings, rules_to_json
from browser_tool.rules.writer.errors import RulesWriteError
from browser_tool.rules.writer.toml_spans import find_section, find_value_span, last_key_line_end

POLICY_KEYS = ("allow", "deny", "allow_all")
MAX_ONE_LINE_CHARS = 88
INDENT = "    "


def _section_of(key: str) -> str:
    return "policy" if key in POLICY_KEYS else "gates"


def _quote(key: str, text: str) -> str:
    # Ask patterns are regexes full of backslashes: a TOML literal string keeps them readable.
    if key == "patterns" and "'" not in text:
        return f"'{text}'"
    return json.dumps(text, ensure_ascii=False)


def render_value(key: str, value: object) -> str:
    """The TOML text of one rule value (a bool, an int or a list of strings)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    items = [_quote(key, str(item)) for item in value]  # type: ignore[attr-defined]
    one_line = "[" + ", ".join(items) + "]"
    if len(one_line) <= MAX_ONE_LINE_CHARS:
        return one_line
    return "[\n" + "".join(f"{INDENT}{item},\n" for item in items) + "]"


def _set_key(text: str, key: str, value_text: str, new_sections: dict[str, list[str]]) -> str:
    """`text` with `key` set to `value_text`; keys of a missing section go to `new_sections`."""
    section = find_section(text, _section_of(key))
    if section is None:
        new_sections.setdefault(_section_of(key), []).append(f"{key} = {value_text}")
        return text
    span = find_value_span(text, section, key)
    if span:
        return text[: span[0]] + value_text + text[span[1] :]
    at = last_key_line_end(text, section)
    lead = "" if at == 0 or text[at - 1] == "\n" else "\n"
    return text[:at] + f"{lead}{key} = {value_text}\n" + text[at:]


def _append_sections(text: str, new_sections: dict[str, list[str]]) -> str:
    for name, lines in new_sections.items():
        gap = "" if not text else ("\n" if text.endswith("\n") else "\n\n")
        text += f"{gap}[{name}]\n" + "".join(f"{line}\n" for line in lines)
    return text


def _others(data: dict[str, Any]) -> dict[str, Any]:
    """`data` without the seven rule keys (and without a policy/gates table left empty)."""
    rest = dict(data)
    for section in ("policy", "gates"):
        table = {k: v for k, v in data.get(section, {}).items() if k not in RULE_KEYS}
        if table:
            rest[section] = table
        else:
            rest.pop(section, None)
    return rest


def _parse(text: str, file_name: str) -> dict[str, Any]:
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise RulesWriteError(f"{file_name} isn't valid TOML: {error}") from error


def _verify(before: dict[str, Any], result: str, rules: Rules, file_name: str) -> None:
    """Refuse a result whose rules differ from `rules` or that changed anything else."""
    problem = RulesWriteError(f"{file_name} can't be rewritten cleanly; edit it by hand")
    try:
        after = tomllib.loads(result)
        settings = settings_from_dict(after)
        HostPolicy.from_strings(settings.policy.allow, settings.policy.deny)
    except (tomllib.TOMLDecodeError, ConfigError, ValueError) as error:
        raise problem from error
    if rules_from_settings(settings) != rules or _others(before) != _others(after):
        raise problem


def replace_rules(text: str, rules: Rules, file_name: str = "the config file") -> str:
    """`text` with the seven rule keys set to `rules`; every other byte of meaning kept.

    Args:
        text: The config file's text (valid TOML).
        rules: The rules to write.
        file_name: For error words.

    Returns:
        The new text. Keys already holding the right value aren't touched.

    Raises:
        RulesWriteError: The text isn't valid TOML, has a form the scanner can't edit, or
            the rewrite didn't read back as exactly `rules` with all else unchanged.
    """
    before = _parse(text, file_name)
    try:
        current = rules_from_settings(settings_from_dict(before))
    except ConfigError as error:
        raise RulesWriteError(f"{file_name} isn't a valid config: {error}") from error
    proposed = rules_to_json(rules)
    result, new_sections = text, {}
    for key in RULE_KEYS:
        if getattr(current, key) != getattr(rules, key):
            result = _set_key(result, key, render_value(key, proposed[key]), new_sections)
    result = _append_sections(result, new_sections)
    _verify(before, result, rules, file_name)
    return result
