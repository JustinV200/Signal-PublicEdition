"""What the digest takes from assignment-check.toml: the school's mail domain.

The routine only lets a school sender confirm a submission, so the runner fills that
domain into its prompt. No file means no school, which is normal and said nowhere. With
a broken file the run goes on with no school domain (nothing is ticked on a school
sender's word) and the runner says so out loud and in the digest email.
"""

import logging
from collections.abc import Callable
from typing import NamedTuple
from urllib.parse import urlsplit

from mail_digest.announce import Announcement
from mail_digest.assignment_check import (
    CheckConfig,
    CheckConfigError,
    MissingConfigError,
)

log = logging.getLogger(__name__)

CONFIG_WARNING = (
    "The mail digest can't use assignment-check.toml (it's broken), so school "
    "emails can't confirm submissions and the assignment check won't run."
)


class School(NamedTuple):
    """The school's mail domain and one host under it, both "" when unknown."""

    domain: str = ""
    host: str = ""


def read_school(load: Callable[[], CheckConfig]) -> tuple[School, bool]:
    """(the school from load(), True), an empty School and True with no config file, or
    (an empty School, False) for a broken one, with the reason logged."""
    try:
        config = load()
    except MissingConfigError:
        return School(), True
    except CheckConfigError as error:
        log.error("assignment check config: %s", error)
        return School(), False
    domain = config.mail_domain
    if not domain:
        return School(), True
    host = urlsplit(config.moodle_base).hostname or ""
    # A Moodle hosted elsewhere must not read as an example of the school's subdomains.
    is_under = host == domain or host.endswith(f".{domain}")
    return School(domain, host if is_under else f"lms.{domain}"), True


def config_alert(run_start: int) -> Announcement:
    """The spoken alert for a config the run couldn't use, on every run until it's fixed."""
    return Announcement(f"config|{run_start}", f"{CONFIG_WARNING} Check its log.")
