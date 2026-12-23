"""LiveGates: ask rules follow the config file between actions; site access never does.

Tmp files only (RulesFiles(tmp_path)); no browser is launched and no dialog opens.
"""

import json
from dataclasses import replace
from pathlib import Path

from support.browser_helpers import headless_settings
from support.fakes import FakeConfirmer, FakeLoginFiller

from browser_tool.actions import ActionContext
from browser_tool.config import GateSettings, load_settings
from browser_tool.rules import RulesFiles, rules_from_settings, rules_to_json
from browser_tool.server.live_gates import LiveGates

ASK_PURCHASE = '[gates]\nalways_confirm = ["purchase"]\n'
ASK_PURCHASE_AND_SEND = '[gates]\nalways_confirm = ["purchase", "send"]\n'


def start(tmp_path: Path, toml: str, *, record_toml: str | None = None):
    """A ctx and LiveGates started from `toml`; the record holds `record_toml` (default: toml)."""
    files = RulesFiles(tmp_path)
    config = files.config_path("desktop")
    config.write_text(toml, encoding="utf-8")
    record = files.record_path("desktop")
    record.parent.mkdir(parents=True)
    approved = tmp_path / "approved.toml"
    approved.write_text(record_toml if record_toml is not None else toml, encoding="utf-8")
    rules = rules_to_json(rules_from_settings(load_settings(approved)))
    record.write_text(json.dumps({"version": 1, "rules": rules}), encoding="utf-8")
    settings = load_settings(config)
    ctx = ActionContext.create(
        replace(headless_settings(tmp_path), gates=settings.gates),
        FakeConfirmer(),
        FakeLoginFiller(),
    )
    return ctx, LiveGates(config, settings.gates, files), config, record


def asks(ctx: ActionContext, category: str) -> bool:
    return ctx.rules.check(category, "x").must_confirm


def test_ask_rule_edits_apply_at_the_next_action(tmp_path: Path) -> None:
    ctx, _, config, _ = start(tmp_path, ASK_PURCHASE)
    assert not asks(ctx, "send")

    # A stricter file needs no new record: nothing in it loosens the old one.
    # Saved after the context was built but before LiveGates exists (main's read, then
    # a save, then the constructor): the first refresh must still apply it.
    config.write_text(ASK_PURCHASE_AND_SEND, encoding="utf-8")
    live = LiveGates(config, ctx.settings.gates, RulesFiles(tmp_path))
    live.refresh(ctx)

    assert asks(ctx, "send")
    assert ctx.settings.gates.always_confirm == ("purchase", "send")


def test_looser_hand_edit_is_ignored_live(tmp_path: Path) -> None:
    ctx, live, config, _ = start(tmp_path, ASK_PURCHASE_AND_SEND)

    config.write_text("[gates]\nalways_confirm = []\n", encoding="utf-8")
    live.refresh(ctx)

    assert asks(ctx, "send")
    assert ctx.settings.gates.always_confirm == ("purchase", "send")


def test_site_access_timeout_and_secret_fields_keep_their_start_values(tmp_path: Path) -> None:
    ctx, live, config, _ = start(tmp_path, ASK_PURCHASE)
    policy, started = ctx.policy, ctx.settings
    # Nothing here loosens the record, so the file is in force; only ask rules may follow it.
    config.write_text(
        "[policy]\ndeny = ['bad.example']\n[gates]\nalways_confirm = ['purchase', 'send']\n"
        "confirm_timeout_s = 30\nallow_secret_fields = true\n",
        encoding="utf-8",
    )
    live.refresh(ctx)

    assert asks(ctx, "send")
    assert ctx.policy is policy
    assert ctx.settings.policy == started.policy
    assert ctx.settings.gates.confirm_timeout_s == started.gates.confirm_timeout_s
    assert ctx.settings.gates.allow_secret_fields is False


def test_broken_file_keeps_the_rules_in_force(tmp_path: Path) -> None:
    ctx, live, config, _ = start(tmp_path, ASK_PURCHASE_AND_SEND)
    before: GateSettings = ctx.settings.gates

    config.write_text("[gates\nbroken", encoding="utf-8")
    live.refresh(ctx)
    live.refresh(ctx)

    assert ctx.settings.gates == before
    assert asks(ctx, "send")
