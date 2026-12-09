"""Shared builders for the guard tables: one book per default preset, a healthy state."""

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path

import pytest

from trading_desk.config import PRESET_NAMES, Settings, load_settings
from trading_desk.guards import BookState, Decision, OrderIntent, check_order

Decide = Callable[..., Decision]


@pytest.fixture(scope="session")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    """Default config with one paper book per preset, each named after its preset."""
    books = "".join(
        f'[[books]]\nname = "{name}"\nmode = "paper"\npot = 10000\npreset = "{name}"\n'
        for name in PRESET_NAMES
    )
    path: Path = tmp_path_factory.mktemp("guards") / "config.toml"
    path.write_text(books, encoding="utf-8")
    return load_settings(path)


def make_state(**changes: object) -> BookState:
    """A well-funded book with no losses. Setting only equity moves day open and peak with
    it, so a row about a small account isn't also a loss; set them explicitly for losses."""
    if "equity" in changes:
        changes = {"day_open_equity": changes["equity"], "peak_equity": changes["equity"]} | (
            changes
        )
    base = BookState(
        pot=D(10000),
        realized_pnl=D(0),
        set_aside=D(0),
        equity=D(4000),
        day_open_equity=D(4000),
        peak_equity=D(4000),
        buying_power=D(10000),
        non_marginable_buying_power=D(10000),
        options_buying_power=D(10000),
        options_trading_level=3,
        open_cost=D(0),
        options_premium_held=D(0),
        margin_short_exposure=D(0),
        orders_last_hour=0,
        has_margin_deficit=False,
        halted=False,
    )
    return replace(base, **changes)


def make_intent(book: str, **changes: object) -> OrderIntent:
    """A $10 opening buy of one share with a strong EV/p, unless overridden."""
    base = OrderIntent(
        book=book,
        symbol="XYZ",
        asset_class="equity",
        side="buy",
        is_opening=True,
        est_cost=D(10),
        position_value=D(0),
        is_leveraged_etf=False,
        qty=D(1),
        ev_pct=5.0,
        probability=0.9,
    )
    return replace(base, **changes)


@pytest.fixture
def decide(settings: Settings) -> Decide:
    """decide(book, state changes, intent changes[, config]) -> check_order's Decision."""

    def run(
        book: str, state_changes: dict, intent_changes: dict, config: Settings = settings
    ) -> Decision:
        intent = make_intent(book, **intent_changes)
        return check_order(intent, make_state(**state_changes), config)

    return run
