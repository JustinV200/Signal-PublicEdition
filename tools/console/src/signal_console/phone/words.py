"""How phone access reads to the owner: the status line, and the feed notes that make it visible.

Every pairing, revoke, preview link, first sign-in of the day and door change
shows as a `note` in the console's feed, so a phone they didn't pair is seen.
"""

from datetime import date, datetime

from signal_console.phone.config import RemoteConfig
from signal_console.phone.devices_file import Device

CONFIG_FILE_FIX = "Turn it off with console phone disable, then on again with console phone enable."
DEVICES_FILE_FIX = (
    "Fix or restore tools/console/.state/remote-devices.json, or delete it and pair the phone "
    "again."
)


def phone_status_words(config: RemoteConfig | None, device_count: int) -> str:
    """`off`, or `ON for pc.tail1234.ts.net · 1 phone paired` (doctor, `console phone status`)."""
    if config is None:
        return "off"
    phones = "phone" if device_count == 1 else "phones"
    return f"ON for {config.host} · {device_count} {phones} paired"


def days_ago(epoch_s: float, now: float) -> str:
    """`today`, `yesterday`, `3 days ago`, counted in local calendar days."""
    days = (_local_date(now) - _local_date(epoch_s)).days
    if days <= 0:
        return "today"
    return "yesterday" if days == 1 else f"{days} days ago"


def paired_ago(paired_at: float, now: float) -> str:
    """`paired today`, `paired yesterday`, `paired 3 days ago`."""
    return f"paired {days_ago(paired_at, now)}"


def door_note(config: RemoteConfig | None) -> str:
    """The note when the phone door opens or closes."""
    if config is None:
        return "Phone access is off."
    return f"Phone access is on for {config.host}."


def paired_note(label: str) -> str:
    """The note when a phone pairs."""
    return f'A phone was paired: "{label}". Not yours? Run console phone revoke --all.'


def signed_in_note(device: Device, now: float) -> str:
    """The note on a phone's first sign-in of the day."""
    return f'A phone signed in: "{device.label}", {paired_ago(device.paired_at, now)}.'


def preview_link_note() -> str:
    """The note when `console phone link` makes a one-time browser link."""
    return "A one-time phone link was made on the PC (console phone link)."


def revoked_note(labels: list[str], is_all: bool) -> str:
    """The note after a revoke; every phone page is signed out with it."""
    if is_all:
        return "Every phone was unpaired and every phone page signed out."
    named = ", ".join(f'"{label}"' for label in labels)
    return f"Unpaired {named}; every phone page was signed out."


def _local_date(epoch_s: float) -> date:
    return datetime.fromtimestamp(epoch_s).astimezone().date()
