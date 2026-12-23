# trading_desk.config

Loads `tools/trading-desk/config.toml` (gitignored, holds API keys) over the code defaults and validates it into frozen dataclasses: books, preset knobs (spec 7.1), hard risk limits (7.17), model per agent role, the trading-API request budget (`trading_rpm`), PDT thresholds, cadences, notifier, the pre-market research run (`[research]`), Finnhub earnings data (`[fundamentals]`: `enabled` and `finnhub_key`, a `Secret`; an empty key turns the feature off), source toggles and the market watcher's stream cap, standing watchlists, crypto news proxies and signal thresholds. Every key is documented in [config.example.toml](../../../config.example.toml).

## Public API

- `load_settings(path=None) -> Settings`; `ConfigError` on any bad value, naming the key.
- `Settings` (with `secret_values()`, every configured secret for log redaction), `Models`, `Book`, `Preset`, `RiskLimits`, `PdtRule`, `Cadences`, `Notifier`, `Research`, `Stream`, `Signals`, `Secret`, `mask_secrets(text, secrets)` (each secret in text replaced by `***`; the daemon log and stored errors use it).
- `DEFAULT_PRESETS`, `DEFAULT_LIMITS`, `PRESET_NAMES`, `CUSTOM_PRESET`, `INSTRUMENTS`.
- Paths: `TOOL_DIR`, `REPO_ROOT`, `DEFAULT_CONFIG_PATH`, `EXAMPLE_CONFIG_PATH`, `STATE_DIR`, `DB_PATH`, `BACKUPS_DIR`, `LOGS_DIR`, `PLANS_DIR`.

Dollar values (`pot`, `set_aside`, `imd_de_minimis_usd`, `margin_min_equity`) are exact `Decimal`s with at most 2 decimals; never float. `Settings.presets`, `limits`, `sources` and `Preset.style_mix` are read-only mappings, so no code can change a limit after load (spec 7.17).

Keys, secrets and the webhook URL are `Secret` objects: they print as `***`. Use `.reveal()` only where the value is sent.

## Files

Each book has a core (`Book.core_pct`, `Book.core`: symbol -> % of book value, `Book.core_targets(book_value)`): broad ETFs code keeps topped up (`trading_desk.rebalance`); the agents trade the rest. `[[books]] core_pct` and `[books.core]` override the preset's default (`DEFAULT_CORES`); the weights must sum to `core_pct` (0 to 99; 0 = off), equities only.

`paths.py` (locations), `core.py` (core defaults and parsing), `secret.py` (masking: `Secret`, `mask_secrets(text, secrets)`), `checks.py` (value validators, `ConfigError`), `knobs.py` (presets and limits), `books.py` (one book), `models.py` (model per agent role, call timeout), `sections.py` (intraday-margin pdt, cadence, notifier, research, fundamentals, sources), `watch.py` (watcher stream, watchlists, crypto news proxies and signals), `settings.py` (`load_settings`).

## Depends on

The standard library only.
