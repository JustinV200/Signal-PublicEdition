"""The GitHub trigger: a PR's or a branch's latest CI run's state changes, through `gh`.

  {"kind": "github", "repo": "owner/project", "pr": 42}
  {"kind": "github", "repo": "owner/project", "branch": "main"}

A PR's state is its state (open, closed, merged) and review decision; a branch's is its
latest run's id, status and conclusion. A change fires once (the first check is a
baseline). The repo and branch are checked against strict patterns and passed as
`--repo=` and `--branch=`, so neither can be read as another option.
"""

import re

from signal_scheduler.checks import CheckContext, Errors, check_int
from signal_scheduler.triggers import TriggerKind, poll_every
from signal_scheduler.triggers.world.common import (
    WorldError,
    check_spec,
    parse_json_output,
    track_state,
)
from signal_scheduler.triggers.world.event import Event, make_event
from signal_scheduler.triggers.world.hook import as_kind_poll
from signal_scheduler.triggers.world.sources import Sources

FIELDS = {"repo", "pr", "branch"}
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9_.][A-Za-z0-9_.-]{0,99}")
BRANCH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]{0,199}")
MAX_PR = 10_000_000
PR_FIELDS = "state,reviewDecision,title,url"
RUN_FIELDS = "databaseId,status,conclusion,workflowName,displayTitle,url"


def validate(spec: dict, ctx: CheckContext) -> Errors:
    """Field errors for a GitHub trigger."""
    errors = check_spec(spec, FIELDS, ctx)
    repo = spec.get("repo")
    if not isinstance(repo, str) or not REPO.fullmatch(repo) or ".." in repo:
        errors["repo"] = "Give the repo as owner/name, such as owner/project."
    if ("pr" in spec) == ("branch" in spec):
        errors["pr"] = "Give either a PR number or a branch, not both or neither."
    elif "pr" in spec:
        error = check_int(spec["pr"], 1, MAX_PR)
        if error:
            errors["pr"] = error
    elif not isinstance(spec["branch"], str) or not _is_branch(spec["branch"]):
        errors["branch"] = "Give a branch name, such as main."
    return errors


def describe(spec: dict) -> str:
    """'PR #42 in owner/project changes state' or 'CI on main in ... changes state'."""
    return f"{_subject(spec)} changes state"


def _subject(spec: dict) -> str:
    what = f"PR #{spec['pr']}" if "pr" in spec else f"CI on {spec['branch']}"
    return f"{what} in {spec['repo']}"


def poll(spec: dict, memory: dict | None, sources: Sources) -> tuple[dict, Event | None]:
    """Check the PR or the branch's latest run.

    Raises:
        WorldError: gh failed or printed something unexpected.
    """
    state, data = _pr(spec, sources) if "pr" in spec else _ci(spec, sources)
    has_changed, memory = track_state(state, memory)
    if not has_changed:
        return memory, None
    return memory, make_event(f"{_subject(spec)}:", state, data)


def _pr(spec: dict, sources: Sources) -> tuple[str, dict]:
    args = ["pr", "view", str(spec["pr"]), f"--repo={spec['repo']}", "--json", PR_FIELDS]
    found = parse_json_output(sources.run_gh(args), "gh pr view")
    if not isinstance(found, dict):
        raise WorldError("gh pr view printed an unexpected shape")
    state = " ".join(str(found.get(key) or "") for key in ("state", "reviewDecision")).strip()
    return state.lower(), {"source": "github", "repo": spec["repo"], "pr": found}


def _ci(spec: dict, sources: Sources) -> tuple[str, dict]:
    args = ["run", "list", f"--repo={spec['repo']}", f"--branch={spec['branch']}"]
    args += ["--limit", "1", "--json", RUN_FIELDS]
    found = parse_json_output(sources.run_gh(args), "gh run list")
    if not isinstance(found, list) or not all(isinstance(run, dict) for run in found):
        raise WorldError("gh run list printed an unexpected shape")
    if not found:
        return "no runs", {"source": "github", "repo": spec["repo"], "run": None}
    run = found[0]
    words = str(run.get("conclusion") or run.get("status") or "unknown").lower()
    state = f"{words} (run {run.get('databaseId')})"
    return state, {"source": "github", "repo": spec["repo"], "run": run}


def _is_branch(name: str) -> bool:
    # git's own ref rules, the parts that matter here: no "..", no "//", no trailing "/".
    return (
        bool(BRANCH.fullmatch(name))
        and ".." not in name
        and "//" not in name
        and (not name.endswith(("/", ".lock")))
    )


KIND = TriggerKind(
    name="github",
    validate=validate,
    describe=describe,
    checked=poll_every,
    poll=as_kind_poll(poll),
)
