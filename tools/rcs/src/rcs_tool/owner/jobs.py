"""Job ids for `[Signal text]` messages to main, in .state/jobs.json (DESIGN.md 9.2 step 4).

rcs_tool.main_link mints one with `secrets` for each of the owner's texts it sends
main and puts it in the message; main passes it back as `rcs_notify(..., reply=True,
job_id=...)`, which then counts as a reply to the owner (no quiet hours, no merge,
no notify cap, under `owner.max_replies_per_hour`). An id lives for
`owner.job_ttl_h`. Only each id's SHA-256 is stored, so a session that reads
jobs.json can't claim the reply exemption with it (as approvals.json, 9.3).
Minting is a read-modify-write under .state/rcs.lock with an atomic replace;
checking only reads. An unknown, expired or malformed id is
simply not live.
"""

import hashlib
import re
import secrets
from datetime import datetime, timedelta

from signal_jsonstate import read_json_object, state_lock, write_json_atomic

from rcs_tool.config import OwnerSettings, StatePaths

JOB_ID_BYTES = 12
# token_urlsafe's alphabet; 12 bytes give 16 characters.
JOB_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{16}$")
_JOBS = "jobs"


def mint_job(paths: StatePaths, owner: OwnerSettings, now: datetime) -> str:
    """Store a new job id that stays live for `owner.job_ttl_h`, dropping expired ones.

    Returns:
        The id.

    Raises:
        StateFileError: The lock or jobs.json failed.
    """
    job_id = secrets.token_urlsafe(JOB_ID_BYTES)
    expires = now + timedelta(hours=owner.job_ttl_h)
    with state_lock(paths.lock):
        jobs = _live_jobs(read_json_object(paths.jobs), now)
        jobs[_hash(job_id)] = expires.isoformat()
        write_json_atomic(paths.jobs, {_JOBS: jobs})
    return job_id


def is_live_job(paths: StatePaths, job_id: str, now: datetime) -> bool:
    """Whether `job_id` was minted and hasn't expired.

    Raises:
        StateFileError: jobs.json exists but can't be read.
    """
    if not JOB_ID_PATTERN.fullmatch(job_id):
        return False
    return _hash(job_id) in _live_jobs(read_json_object(paths.jobs), now)


def _hash(job_id: str) -> str:
    """The stored form of a job id: its SHA-256, hex."""
    return hashlib.sha256(job_id.encode("utf-8")).hexdigest()


def _live_jobs(state: dict, now: datetime) -> dict[str, str]:
    """The stored id hashes whose expiry is readable and still ahead."""
    jobs = state.get(_JOBS)
    if not isinstance(jobs, dict):
        return {}
    live = {}
    for job_hash, expires in jobs.items():
        try:
            if datetime.fromisoformat(expires) > now:
                live[job_hash] = expires
        except (TypeError, ValueError):
            continue  # unreadable: never live, and dropped at the next mint
    return live
