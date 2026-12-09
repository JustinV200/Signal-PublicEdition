"""Settings loading: bad configs, exact money, secret masking and the example file."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from trading_desk.config import (
    DEFAULT_LIMITS,
    DEFAULT_PRESETS,
    EXAMPLE_CONFIG_PATH,
    ConfigError,
    load_settings,
)

BOOK = '[[books]]\nname = "a"\nmode = "paper"\npot = 100\npreset = "aggressive"\n'


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "text",
    [
        "typo_key = 1",
        BOOK.replace('"aggressive"', '"yolo"'),
        BOOK.replace("pot = 100", "pot = 0"),
        BOOK.replace("pot = 100", "pot = 100.123"),
        BOOK + "set_aside = -1\n",
        BOOK.replace('"paper"', '"live"'),
        BOOK + BOOK,
        BOOK + "[books.custom]\nmax_position_pct = 5\n",
        BOOK + "core_pct = 20\n[books.core]\nVTI = 15\n",  # weights don't sum to core_pct
        BOOK + "core_pct = 10\n",  # a core_pct with no holdings
        BOOK + '[books.core]\n"BTC/USD" = 10\n',  # crypto can't be core
        BOOK + "[books.core]\nVTI = 100\n",  # no active sleeve left
        "[presets.balanced]\nmax_position_pct = 150",
        '[presets.balanced]\ninstruments = ["stock", "futures"]',
        "[presets.balanced]\nstyle_mix = { day = 50, swing = 10, long = 10 }",
        "[limits.aggressive]\nmax_orders_per_hour = 0",
        "[limits.aggressive]\ndaily_loss_pct = true",
        "[models]\ncall_timeout_seconds = 5",
        '[models]\ndecider = ""',
        '[notifier]\nkind = "webhook"',
        '[cadence]\neod_time = "25:99"',
        "[trading]\nrpm = 201",
        "[stream]\nmax_symbols = 31",
        '[stream]\nwatchlist_crypto = ["BTCUSD"]',
        '[stream]\nmax_symbols = 1\nwatchlist_stocks = ["SPY", "QQQ"]',
        '[stream.crypto_news_proxies]\nBTCUSD = ["COIN"]',
        '[stream.crypto_news_proxies]\n"BTC/USD" = ["ETH/USD"]',
        '[stream.crypto_news_proxies]\n"BTC/USD" = "COIN"',
        "[signals]\nmomentum_bars = 30",
        "[signals]\nday_move_pct_crypto = 0",
        "not toml [",
    ],
)
def test_bad_config_is_refused(tmp_path: Path, text: str) -> None:
    with pytest.raises(ConfigError):
        load_settings(_write(tmp_path, text))


@pytest.mark.parametrize(
    "text",
    ['books = "PKSECRET"', 'books = ["PKSECRET"]', 'pack = "PKSECRET"'],
)
def test_wrong_shape_error_names_the_type_not_the_value(tmp_path: Path, text: str) -> None:
    # The daemon logs a config error before it knows which values to mask.
    with pytest.raises(ConfigError) as caught:
        load_settings(_write(tmp_path, text))
    assert "SECRET" not in str(caught.value)


@pytest.mark.parametrize(
    ("extra", "core_pct", "core"),
    [
        ("", 10.0, {"QQQ": 10.0}),  # the aggressive preset's default
        ("core_pct = 0\n", 0.0, {}),  # core off
        ("[books.core]\nvti = 25\nBND = 15.5\n", 40.5, {"VTI": 25.0, "BND": 15.5}),
    ],
)
def test_book_core(tmp_path: Path, extra: str, core_pct: float, core: dict) -> None:
    (book,) = load_settings(_write(tmp_path, BOOK + extra)).books
    assert (book.core_pct, dict(book.core)) == (core_pct, core)


def test_custom_book_layers_its_knobs_over_balanced(tmp_path: Path) -> None:
    # A TOML float pot must land as exact cents, not a binary float.
    text = BOOK.replace('"aggressive"', '"custom"').replace("pot = 100", "pot = 100.10")
    text += "[books.custom]\nmax_position_pct = 40\n[books.custom_limits]\ndaily_loss_pct = 9\n"
    settings = load_settings(_write(tmp_path, text))
    book = settings.books[0]
    assert book.pot == Decimal("100.10")
    assert settings.preset_for(book) == replace(DEFAULT_PRESETS["balanced"], max_position_pct=40)
    assert settings.limits_for(book) == replace(DEFAULT_LIMITS["balanced"], daily_loss_pct=9)


def test_secrets_never_show_in_repr_or_str(tmp_path: Path) -> None:
    text = 'fred_api_key = "FREDKEY789"\n[notifier]\nkind = "webhook"\n'
    text += 'webhook_url = "https://hook.example/TOKEN000"\n'
    text += BOOK.replace('"paper"', '"live"') + 'key_id = "KEYID123"\nsecret_key = "SECRET456"\n'
    settings = load_settings(_write(tmp_path, text))
    shown = f"{settings!r} {settings} {settings.books[0]} {settings.notifier.webhook_url}"
    for secret in ("KEYID123", "SECRET456", "FREDKEY789", "TOKEN000"):
        assert secret not in shown
    assert settings.books[0].secret_key.reveal() == "SECRET456"


def test_example_config_loads_to_the_code_defaults(tmp_path: Path) -> None:
    # Guards drift between config.example.toml and the defaults in code; books are examples only.
    example = load_settings(EXAMPLE_CONFIG_PATH)
    defaults = load_settings(tmp_path / "missing.toml")
    assert replace(example, books=()) == defaults
    assert len(example.books) == 3
