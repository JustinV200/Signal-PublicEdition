"""Public API of signal_console.phone: the phone door's config, paired phones and their words.

Stdlib only (plus packages/jsonstate's atomic writes) and below the server, so
`console doctor`, `console phone` and the server's phone door (server/remote)
all read the same files the same way.
"""

from signal_console.phone.config import (
    RemoteConfig,
    RemoteConfigError,
    load_remote_config,
    parse_remote_config,
    save_remote_config,
)
from signal_console.phone.devices import IDLE_EXPIRY_S, MAX_DEVICES, PAIR_KEY_TTL_S, PhoneDevices
from signal_console.phone.devices_file import Device, DevicesFileError, PhoneError
from signal_console.phone.words import (
    CONFIG_FILE_FIX,
    DEVICES_FILE_FIX,
    days_ago,
    door_note,
    paired_ago,
    paired_note,
    phone_status_words,
    preview_link_note,
    revoked_note,
    signed_in_note,
)

__all__ = [
    "CONFIG_FILE_FIX",
    "DEVICES_FILE_FIX",
    "IDLE_EXPIRY_S",
    "MAX_DEVICES",
    "PAIR_KEY_TTL_S",
    "Device",
    "DevicesFileError",
    "PhoneDevices",
    "PhoneError",
    "RemoteConfig",
    "RemoteConfigError",
    "days_ago",
    "door_note",
    "load_remote_config",
    "paired_ago",
    "paired_note",
    "parse_remote_config",
    "phone_status_words",
    "preview_link_note",
    "revoked_note",
    "save_remote_config",
    "signed_in_note",
]
