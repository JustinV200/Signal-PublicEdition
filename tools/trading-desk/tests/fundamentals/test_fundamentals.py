"""Finnhub client and parsing, the feature's on/off switch, and the earnings flags.
No network: a fake opener answers every request."""

import json
import urllib.error
from datetime import UTC, date, datetime
from decimal import Decimal as D
from pathlib import Path

import pytest

from trading_desk.config import Secret, load_settings
from trading_desk.fundamentals import (
    EarningsData,
    EarningsEvent,
    EarningsFlagger,
    FinnhubAuthError,
    FinnhubClient,
    FinnhubRateLimited,
    FinnhubUnreachable,
    build_earnings,
    fetch_earnings,
    reported_flags,
)

KEY = "FINNHUBKEY123"
NETWORK_DOWN = 0  # FakeFinnhub status: every request times out
TODAY = date(2026, 12, 9)  # a Wednesday
AT = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)
CALENDAR = {
    "earningsCalendar": [
        {"symbol": "AAPL", "date": "2026-12-10", "hour": "amc", "epsEstimate": 1.5,
         "epsActual": None, "revenueEstimate": 90e9, "revenueActual": None},
        # Malformed rows are skipped: a bad or missing date, a bool or string number.
        {"symbol": "AAPL", "date": "not-a-date", "hour": "bmo"},
        {"symbol": "AAPL", "hour": "bmo"},
        {"symbol": "AAPL", "date": "2026-12-11", "epsEstimate": True},
        {"symbol": "AAPL", "date": "2026-12-12", "epsActual": "1.2"},
        {"symbol": "MSFT", "date": "2026-12-10", "hour": "bmo"},  # another symbol: skipped
    ]
}  # fmt: skip
SURPRISES = [
    {"symbol": "AAPL", "period": "2026-09-30", "actual": 1.1, "estimate": 1.0},
    {"symbol": "AAPL", "period": "2026-06-30", "actual": 0.9, "estimate": None},
    {"symbol": "AAPL", "actual": 0.8},  # no period: skipped
]


class FakeFinnhub:
    """An opener answering by path; `status` makes every request fail with that HTTP code."""

    def __init__(self, status: int | None = None) -> None:
        self.status = status
        self.requests: list = []

    def __call__(self, request, timeout: float) -> bytes:
        self.requests.append(request)
        if self.status == NETWORK_DOWN:
            raise urllib.error.URLError(TimeoutError("timed out"))
        if self.status is not None:
            raise urllib.error.HTTPError(request.full_url, self.status, "no", {}, None)
        answer = CALENDAR if "/calendar/earnings" in request.full_url else SURPRISES
        return json.dumps(answer).encode()


def _client(opener: FakeFinnhub) -> FinnhubClient:
    return FinnhubClient(Secret(KEY), opener, sleep=lambda _: None, monotonic=lambda: 0.0)


def test_fetch_parses_calendar_and_surprises_with_key_only_in_header():
    opener = FakeFinnhub()
    symbols = ["aapl", "BTC/USD", "AAPL261218C00200000"]  # the option counts as AAPL
    result = fetch_earnings(_client(opener), symbols, TODAY, with_surprises=True)
    (event,) = result.events["AAPL"]
    assert (event.day, event.hour, event.eps_estimate) == (date(2026, 12, 10), "amc", D("1.5"))
    assert not event.is_reported and event.revenue_estimate == D("90000000000.0")
    assert [s.surprise_pct for s in result.surprises] == [10.0, None]
    assert len(opener.requests) == 2  # crypto never called, the option deduped to AAPL
    for request in opener.requests:
        assert KEY not in request.full_url and request.get_header("X-finnhub-token") == KEY


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, FinnhubAuthError),
        (429, FinnhubRateLimited),
        (NETWORK_DOWN, FinnhubUnreachable),
        (500, None),
    ],
)
def test_fetch_errors_stop_the_round_or_skip_the_symbol(status, error):
    client = _client(FakeFinnhub(status))
    if error is not None:
        with pytest.raises(error) as raised:
            fetch_earnings(client, ["AAPL"], TODAY, with_surprises=False)
        assert KEY not in str(raised.value)
        return
    result = fetch_earnings(client, ["AAPL"], TODAY, with_surprises=False)
    assert result.events == {} and result.failed == ("AAPL",)


@pytest.mark.parametrize(
    ("table", "is_on"),
    [("", False), ('finnhub_key = ""\n', False), (f'finnhub_key = "{KEY}"\n', True),
     (f'enabled = false\nfinnhub_key = "{KEY}"\n', False)],
)  # fmt: skip
def test_feature_is_off_without_a_key(tmp_path: Path, table, is_on):
    path = tmp_path / "config.toml"
    path.write_text(f"[fundamentals]\n{table}", encoding="utf-8")
    settings = load_settings(path)
    assert (build_earnings(settings.fundamentals) is not None) == is_on
    assert KEY not in repr(settings)  # masked; still redacted from logs when set
    assert (KEY in settings.secret_values()) == (KEY in table)


def _event(day: date, actual: str | None) -> EarningsEvent:
    return EarningsEvent("AAPL", day, "amc", D("1.5"), None if actual is None else D(actual))


def test_earnings_soon_fires_once_per_held_symbol_per_day():
    # Fri 12-11 is 2 trading days after Wed 12-09; Mon 12-14 is 3.
    data = EarningsData((_event(date(2026, 12, 11), None),))
    flagger = EarningsFlagger()
    (flag,) = flagger.soon(data, ["aapl", "BTC/USD"], TODAY, AT)
    assert flag.kind == "earnings_soon"
    assert "2026-12-11 after close, in 2 trading days" in flag.detail
    assert flagger.soon(data, ["AAPL"], TODAY, AT) == []
    assert len(flagger.soon(data, ["AAPL"], date(2026, 12, 10), AT)) == 1
    later = EarningsData((_event(date(2026, 12, 14), None),))
    assert EarningsFlagger().soon(later, ["AAPL"], TODAY, AT) == []
    assert EarningsFlagger().soon(data, ["MSFT"], TODAY, AT) == []  # not held


def test_earnings_reported_only_when_a_cached_row_gains_its_actual():
    day = date(2026, 12, 8)
    old = EarningsData((_event(day, None),))
    new = {"AAPL": (_event(day, "1.65"),)}
    (flag,) = reported_flags(old, new, ["AAPL"], AT)
    assert flag.kind == "earnings_reported" and "+10.00%" in flag.detail
    assert flag.priority == 80  # held bonus
    assert reported_flags(EarningsData(), new, [], AT) == []  # first fetch ever: no flood
    assert reported_flags(EarningsData(new["AAPL"]), new, [], AT) == []  # already known
