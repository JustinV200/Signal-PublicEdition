"""Load and check the owner's assignment-check.toml into a CheckConfig.

Setup copies it from assignment-check.example.toml and asks for every value. It is
checked here, at the boundary, so a typo can't turn into a visit to the wrong host or
a check of nothing: bases must be https with no path beyond Classroom's /u/N slot,
tags and ids must be plain tokens, a Classroom course needs its class name, and an
unknown table or key is refused. The mail digest also reads the file (for the school's
domain), so only the checker refuses a wrong number of courses (load_checker_config):
none at all, as between terms, or more than one visit can hold.
"""

import re
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

from mail_digest.assignment_check.courses import (
    CLASSROOM,
    CLASSROOM_LISTS,
    MAX_PAGES_PER_VISIT,
    MOODLE,
    MOODLE_LISTS,
    CheckConfig,
    Course,
)

# A life/ course tag ("chem-120") and a site's course id (Moodle's ?id=, Classroom's id).
TAG = re.compile(r"[a-z0-9][a-z0-9-]{0,40}")
SITE_ID = re.compile(r"[A-Za-z0-9_-]{1,40}")
# The only path a base may have: none, or Classroom's account slot.
BASE_PATH = re.compile(r"(/u/[0-9])?")
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
DOMAIN = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+")
# Every table the file may have, with its keys. A misspelt one would drop courses quietly.
KNOWN_KEYS = {
    "school": {"mail_domain"},
    MOODLE: {"base", "courses"},
    CLASSROOM: {"base", "account", "courses"},
}


class CheckConfigError(ValueError):
    """The config file is missing, isn't TOML, or has a bad value (the message says which)."""


class MissingConfigError(CheckConfigError):
    """There's no config file at all: the owner hasn't set the checker up."""


def load_check_config(path: Path) -> CheckConfig:
    """Read path into a CheckConfig. Raises CheckConfigError (missing file or bad value)."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise MissingConfigError(f"{path.name} not found: run `setup mail-digest`") from error
    except (OSError, ValueError) as error:  # unreadable, not UTF-8, or a TOML error
        raise CheckConfigError(f"can't read {path.name}: {error}") from error
    _refuse_unknown(data)
    moodle, classroom = _table(data, MOODLE), _table(data, CLASSROOM)
    courses = tuple(_course(MOODLE, entry) for entry in _list(moodle, "courses")) + tuple(
        _course(CLASSROOM, entry) for entry in _list(classroom, "courses")
    )
    sites = {course.site for course in courses}
    account = str(classroom.get("account", ""))
    if CLASSROOM in sites and not EMAIL.fullmatch(account):
        raise CheckConfigError("[classroom] account must be the school Google account's email")
    return CheckConfig(
        moodle_base=_base(moodle.get("base", ""), "[moodle] base", MOODLE in sites),
        classroom_base=_base(classroom.get("base", ""), "[classroom] base", CLASSROOM in sites),
        classroom_account=account.casefold(),
        courses=courses,
        mail_domain=_mail_domain(_table(data, "school")),
    )


class NoCoursesError(CheckConfigError):
    """The file is fine but lists no course, so there's nothing to check."""


def load_checker_config(path: Path) -> CheckConfig:
    """load_check_config for a check, which needs courses that one visit per site can hold.

    Raises NoCoursesError if there are none, else CheckConfigError as load_check_config does.
    """
    config = load_check_config(path)
    if not config.courses:
        raise NoCoursesError("no courses: add them under [moodle] or [classroom]")
    _refuse_too_many(config.courses)
    return config


def _refuse_too_many(courses: tuple[Course, ...]) -> None:
    """Raise if a site's courses make more pages than one visit plan may hold."""
    for site, lists in ((MOODLE, MOODLE_LISTS), (CLASSROOM, CLASSROOM_LISTS)):
        count = sum(course.site == site for course in courses)
        limit = MAX_PAGES_PER_VISIT // len(lists)
        if count > limit:
            raise CheckConfigError(f"[{site}] has {count} courses; a check can visit {limit}")


def _refuse_unknown(data: dict) -> None:
    """Raise for a table or key the checker doesn't know."""
    for name in data:
        if name not in KNOWN_KEYS:
            raise CheckConfigError(f"unknown table or key {name!r}")
        unknown = sorted(set(_table(data, name)) - KNOWN_KEYS[name])
        if unknown:
            raise CheckConfigError(f"[{name}] has unknown key {unknown[0]!r}")


def _mail_domain(school: dict) -> str:
    """[school] mail_domain, lowercased ("" if it isn't set)."""
    domain = str(school.get("mail_domain", "")).casefold()
    if domain and not DOMAIN.fullmatch(domain):
        raise CheckConfigError("[school] mail_domain must be a domain like school.edu")
    return domain


def _table(data: dict, name: str) -> dict:
    """data[name] as a table ({} if absent)."""
    table = data.get(name, {})
    if not isinstance(table, dict):
        raise CheckConfigError(f"[{name}] must be a table")
    return table


def _list(table: dict, name: str) -> list[str]:
    """table[name] as a list of strings ([] if absent)."""
    entries = table.get(name, [])
    if not isinstance(entries, list) or not all(isinstance(e, str) for e in entries):
        raise CheckConfigError(f"{name} must be a list of strings")
    return entries


def _base(value: object, label: str, is_used: bool) -> str:
    """An https base URL with no query, fragment or trailing slash ("" for an unused site)."""
    if not is_used:
        return ""
    try:
        parts = urlsplit(str(value))
        is_ok = (
            parts.scheme == "https"
            and parts.hostname is not None
            and parts.port is None
            and not (parts.query or parts.fragment or parts.username)
            and BASE_PATH.fullmatch(parts.path) is not None
        )
    except ValueError:  # a port that isn't a number, or a broken [address]
        is_ok = False
    if not is_ok:
        raise CheckConfigError(f"{label} must be an https address like https://lms.school.edu")
    return f"https://{parts.hostname}{parts.path}"


def _course(site: str, entry: str) -> Course:
    """One "tag:id" (Moodle) or "tag:id:class name" (Classroom) entry, checked."""
    tag, _, rest = entry.partition(":")
    site_id, _, class_name = rest.partition(":")
    if not TAG.fullmatch(tag):
        raise CheckConfigError(f"course tag {tag!r} must be lowercase letters, digits and -")
    if not SITE_ID.fullmatch(site_id):
        raise CheckConfigError(f"course {tag}: id must be letters, digits, _ or -")
    if site == CLASSROOM and not class_name.strip():
        raise CheckConfigError(f"course {tag}: a Classroom course needs its class name")
    return Course(tag, site, site_id, class_name=class_name.strip())
