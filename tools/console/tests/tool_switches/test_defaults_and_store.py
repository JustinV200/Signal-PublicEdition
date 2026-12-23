"""The defaults table matches setup's registry, and the store keeps defaults until touched."""

import json

from signal_console.paths import REPO_ROOT
from signal_console.tool_switches import SHOW_TAB_DEFAULTS, set_show_tab, show_tab

TOOLS_JSON = REPO_ROOT / "tools" / "setup" / "src" / "signal_setup" / "data" / "tools.json"
# Tools with no switch at all (setup active's UNSWITCHABLE).
UNSWITCHABLE = {"console", "setup", "publish", "phone-app"}


def test_every_switchable_setup_tool_has_a_defaults_row():
    registered = {t["id"] for t in json.loads(TOOLS_JSON.read_text(encoding="utf-8"))["tools"]}

    assert registered - UNSWITCHABLE <= set(SHOW_TAB_DEFAULTS)  # extra rows (rooms, fleet) are fine
    assert not UNSWITCHABLE & set(SHOW_TAB_DEFAULTS)


def test_default_applies_until_touched_then_the_choice_sticks(tmp_path):
    path = tmp_path / "tool-switches.json"
    assert (show_tab(path, "mail"), show_tab(path, "vault")) == (True, False)

    set_show_tab(path, "mail", False)
    set_show_tab(path, "vault", True)

    assert (show_tab(path, "mail"), show_tab(path, "vault")) == (False, True)
