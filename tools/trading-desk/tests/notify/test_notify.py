"""Notifier backends, factory and message formatters, all with fakes (no network, no uv)."""

import json
import subprocess
from datetime import datetime
from decimal import Decimal

import pytest

from trading_desk.config import Notifier as NotifierConfig
from trading_desk.config import Secret
from trading_desk.guards import DAILY_LOSS, LimitTrip
from trading_desk.notify import (
    LogNotifier,
    RcsNotifier,
    Trade,
    WebhookNotifier,
    build_notifier,
    daily_summary_text,
    limit_trip_text,
    paper_day_text,
    paper_started_text,
    trade_text,
    usage_out_text,
)
from trading_desk.notify.messages import signed_money

SECRET = "https://hooks.example/TOKEN123"


def test_factory_picks_backend_per_kind() -> None:
    assert isinstance(build_notifier(NotifierConfig(kind="none")), LogNotifier)
    assert isinstance(build_notifier(NotifierConfig(kind="rcs")), RcsNotifier)
    hook = build_notifier(NotifierConfig(kind="webhook", webhook_url=Secret(SECRET)))
    assert isinstance(hook, WebhookNotifier)


def test_webhook_posts_json_and_failure_returns_false(caplog) -> None:
    seen = []

    def ok(request, timeout):
        seen.append(request)
        return 200

    assert WebhookNotifier(SECRET, ok).send("hi -1") is True
    assert json.loads(seen[0].data) == {"text": "hi -1"}
    assert seen[0].get_method() == "POST"

    def boom(request, timeout):
        raise OSError(SECRET)

    assert WebhookNotifier(SECRET, boom).send("x") is False
    assert WebhookNotifier(SECRET, lambda r, t: 500).send("x") is False
    assert "TOKEN123" not in caplog.text  # failures log the class name only


@pytest.mark.parametrize(
    "failure", [3, OSError("no uv"), subprocess.TimeoutExpired("uv", 1), ValueError("NUL")]
)
def test_rcs_failure_returns_false_and_text_is_one_argv_item(failure) -> None:
    def runner(argv):
        assert argv[-2:] == ["--", "-rm; echo $x"]  # text stays one item after "--"
        if isinstance(failure, int):
            return failure
        raise failure

    assert RcsNotifier(runner).send("-rm; echo $x") is False


def test_rcs_zero_exit_returns_true() -> None:
    assert RcsNotifier(lambda argv: 0).send("ok") is True


def test_formatters_show_amounts_and_signs_without_secrets() -> None:
    trip = LimitTrip(
        DAILY_LOSS, "aggr", Decimal("16.50"), Decimal("15"), "aggr: down $16.50, limit $15"
    )
    when = datetime(2026, 12, 8, 16, 0)
    cases = [
        (
            trade_text(Trade("aggr", "filled", "buy", "AAPL", "2 shares", Decimal("1234.5"))),
            ["BUY", "$1,234.50"],
        ),
        (limit_trip_text(trip), ["aggr", DAILY_LOSS, "16.50", "15"]),
        (usage_out_text("aggr", "AAPL", "sell"), ["sell AAPL"]),
        (
            daily_summary_text("aggr", "2026-12-08", 3, Decimal("-4"), Decimal("96")),
            ["-$4.00", "$96.00", "3 trades"],
        ),
        (paper_day_text("aggr", 5, Decimal("12.3"), 1), ["+$12.30", "1 errors"]),
        (paper_started_text("2026-12-08", ["a", "b"], when), ["a, b", "16:00"]),
    ]
    assert signed_money(Decimal("-0.004")) == "+$0.00"
    for text, wanted in cases:
        assert all(w in text for w in wanted), text
        assert "TOKEN123" not in text
