"""The `Phone access` row: off, or ON for <host> with how many phones are paired.

A local read of .state/remote.json and remote-devices.json; it says what the
files allow, so a door that couldn't bind its port still reads ON here (the
feed note and server.log say why it didn't open).
"""

from signal_console.health.inputs import HealthPaths
from signal_console.health.row import ATTENTION, OK, HealthRow
from signal_console.paths import PHONE_DEVICES_FILE, REMOTE_CONFIG_FILE
from signal_console.phone import (
    DevicesFileError,
    PhoneDevices,
    RemoteConfigError,
    load_remote_config,
    phone_status_words,
)

ROW_ID = "phone-access"
ROW_NAME = "Phone access"


def phone_row(paths: HealthPaths) -> HealthRow:
    """OK when off or on with a valid config; attention when either phone file is bad."""
    try:
        config = load_remote_config(paths.state_dir / REMOTE_CONFIG_FILE)
    except RemoteConfigError as error:
        words = f"Phone access is shut because {error}."
        fix = "Turn it off with console phone disable, then on again with console phone enable."
        return HealthRow(ROW_ID, ROW_NAME, ATTENTION, "invalid", words, fix)
    if config is None:
        return HealthRow(ROW_ID, ROW_NAME, OK, "off", "Phone access is off.")
    try:
        count = len(PhoneDevices(paths.state_dir / PHONE_DEVICES_FILE).devices())
    except DevicesFileError as error:
        # Paired phones get a 503 (never "unpaired") until the file reads again.
        words = f"Phone access is ON for {config.host}, but {error}."
        fix = "Fix or restore .state/remote-devices.json, or delete it and pair the phone again."
        return HealthRow(ROW_ID, ROW_NAME, ATTENTION, "devices file", words, fix)
    words = f"Phone access is {phone_status_words(config, count)}."
    return HealthRow(ROW_ID, ROW_NAME, OK, "on", words)
