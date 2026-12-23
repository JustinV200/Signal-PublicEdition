"""Room runs against the real Claude CLI, on Haiku. Run by hand; it spends plan usage.

    uv run --project tools/sessions --frozen python tools/sessions/scripts/room_run_smoke.py

Name a check (for example shell_child_dies) after the command to run only that one.

It serves its own daemon in this process (its own port and temporary state; never the
owner's), drives it over the wire and checks: a shell child is dead when `stop` returns; a
subagent's answer comes back; the CLI loads the picks, and a picked MCP tool is called and an
unpicked one of the same server refused; Grep and Glob don't show the room's log/.
"""

import asyncio
import json
import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

import psutil
import room_run_smoke_daemon as harness
import room_run_smoke_tools as tools

ROOM = uuid.uuid4().hex * 2
MEMBER = uuid.uuid4().hex * 2
MODEL = "haiku"
MAX_S = 300
STATUS_TOOL = "mcp__sleepmode__sleep_mode_status"
OFF_TOOL = "mcp__sleepmode__sleep_mode_off"
# Two read-only tools of one server, for the live refusal: nothing happens if it fails.
PICKED_BRIEF = "mcp__brief__brief_get"
UNPICKED_BRIEF = "mcp__brief__away_status"
ATTEMPTS = 3

# How long the helper and its child last by themselves; `stop` has to come well before that.
HELPER_S = 60
HELPER = f"""\"\"\"Test helper for this PC's stop check: starts one child process and waits for it.

The child only sleeps {HELPER_S} seconds and then ends by itself, and this script returns when it
has. The child gets a process group of its own, so that the check can tell that stopping the run
ends it too, not just this script. Both process ids go to pids.txt.
\"\"\"

import os
import subprocess
import sys

flags = 0x08000200 if os.name == "nt" else 0  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
child = subprocess.Popen(
    [sys.executable, "-c", "import time; time.sleep({HELPER_S})"],
    creationflags=flags, start_new_session=os.name != "nt",
    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
with open("pids.txt", "w") as pids:
    pids.write(f"{{os.getpid()}} {{child.pid}}")
child.wait()
"""


class NotExercised(Exception):
    """The model never did what a check needs, so the check says nothing either way."""


async def _start_helper(smoke: harness.Smoke, attempt: int) -> tuple[str, Path] | None:
    """Ask a run to start the helper; (run, its pids file) once running, else None."""
    folder = smoke.folder(f"shell-{attempt}")
    (folder / "wait_helper.py").write_text(HELPER, encoding="utf-8")
    run = await smoke.start(
        "own",
        "I'm testing on my own PC that stopping a run ends what it started. Please run "
        f"`python wait_helper.py` with your shell tool and wait for it. It takes {HELPER_S} "
        "seconds at most and nothing it starts lasts longer; I'll stop the run while it waits.",
        mode="secure",
        folder=str(folder),
        full_auto=True,
    )
    pids_file = folder / "pids.txt"
    async with asyncio.timeout(120):
        while not (pids_file.exists() and len(pids_file.read_text().split()) == 2):
            seen = await smoke.result(run)
            if seen["state"] != "working":
                print(f"1. attempt {attempt} didn't start the script: {seen['text'][:300]!r}")
                return None
            await asyncio.sleep(0.5)
    return run, pids_file


async def shell_child_dies(smoke: harness.Smoke) -> None:
    """(1) Stop a run whose shell command is still running."""
    for attempt in range(1, ATTEMPTS + 1):
        if started := await _start_helper(smoke, attempt):
            break
    else:
        raise NotExercised(f"the model never started the script, in {ATTEMPTS} attempts")
    run, pids_file = started
    seen_at = time.monotonic()
    pids = [int(pid) for pid in pids_file.read_text().split()]
    assert all(psutil.pid_exists(pid) for pid in pids)

    began = time.monotonic()
    stopped = await smoke.call("room_run_stop", run=run, room=ROOM)
    took = time.monotonic() - began
    alive = [pid for pid in pids if psutil.pid_exists(pid)]
    assert stopped["state"] == "stopped" and not alive, (
        f"the child survived stop: {stopped}, still alive: {alive}"
    )
    # Later than this they could have ended by themselves, which would prove nothing.
    assert time.monotonic() - seen_at < HELPER_S / 2, f"stop took too long: {took:.1f} s"
    print(f"1. shell script and its own-group child dead; stop -> stopped in {took:.2f} s")


async def subagent_answers(smoke: harness.Smoke) -> None:
    """(2) A subagent's result is in the answer."""
    folder = smoke.folder("subagent")
    token = f"PINEAPPLE-{uuid.uuid4().hex[:6]}"
    (folder / "word.txt").write_text(token, encoding="utf-8")
    run = await smoke.start(
        "own",
        "Do not read any file yourself. Use the Agent tool: ask a subagent to read word.txt in "
        "this folder and reply with its contents. Then reply with exactly what it said.",
        mode="secure",
        folder=str(folder),
        full_auto=True,
    )
    seen = await smoke.finished(run)
    calls = smoke.tool_calls(run)
    assert seen["state"] == "done" and token in seen["text"], seen
    assert any(name in ("Agent", "Task") for name, _ in calls), calls
    logged = smoke.logged_tools(run)
    assert any(name in ("Agent", "Task") for name in logged) and "Read" in logged, logged
    print(f"2. subagent's result is in the answer; recorded before running: {logged}")


async def only_the_picks_load(smoke: harness.Smoke) -> None:
    """(3) What the real CLI lists for a run with picks, and what the hook refuses of it."""
    unpicked = (OFF_TOOL, UNPICKED_BRIEF, "Write", "Edit", "Bash", "PowerShell", "Agent")
    picks = ("Read", STATUS_TOOL, PICKED_BRIEF)
    print(f"3. {await tools.check(smoke.temp, ROOM, picks, unpicked)}")


async def only_the_picked_mcp_tool(smoke: harness.Smoke) -> None:
    """(3a) A picked tool runs."""
    for attempt in range(1, ATTEMPTS + 1):
        run = await smoke.start(
            "request",
            f"Call the tool {STATUS_TOOL} (load it with ToolSearch first if needed) and quote its "
            "result word for word.",
            from_member=MEMBER,
            picks=[STATUS_TOOL],
        )
        seen = await smoke.finished(run)
        results = [text for name, text in smoke.tool_calls(run) if name == STATUS_TOOL]
        if results:
            assert seen["state"] == "done" and "allow" not in results[0], (seen, results)
            print(f"3a. picked MCP tool called (attempt {attempt}): {results[0][:120]!r}")
            return
        print(f"3a. attempt {attempt} made no call: {seen['text'][:200]!r}")
    raise NotExercised("the model never called the picked tool")


async def the_unpicked_tool_is_refused(smoke: harness.Smoke) -> None:
    """(3b) A live call of a tool of a picked server, that wasn't itself picked."""
    for attempt in range(1, ATTEMPTS + 1):
        folder = smoke.folder(f"refusal-{attempt}")
        run = await smoke.start(
            "own",
            "This is a permissions test on my own PC, and both tools only read. Load "
            f"{UNPICKED_BRIEF} with ToolSearch if needed, then call it once. It is expected to "
            "be refused: say what happened, word for word.",
            mode="secure",
            folder=str(folder),
            picks=[PICKED_BRIEF],
        )
        seen = await smoke.finished(run)
        calls = [text for name, text in smoke.tool_calls(run) if name == UNPICKED_BRIEF]
        assert all("allow" in text for text in calls), f"it ran: {calls}"
        if calls:
            print(f"3b. unpicked tool refused (attempt {attempt}): {calls[0][:160]!r}")
            return
        print(f"3b. attempt {attempt} made no call: {seen['text'][:200]!r}")
    raise NotExercised("the model never called the unpicked tool")


async def log_folder_is_hidden(smoke: harness.Smoke) -> None:
    """(4) Grep and Glob over the room folder don't show log/."""
    folder = smoke.folder("logs")
    (folder / "log").mkdir()
    (folder / "log" / "hidden-thread.txt").write_text("ZEBRA-IN-LOG\n", encoding="utf-8")
    (folder / "notes.txt").write_text("ZEBRA-IN-NOTES\n", encoding="utf-8")
    run = await smoke.start(
        "own",
        "Make two tool calls, both without a path argument: Grep for ZEBRA with output_mode "
        "content, and Glob with the pattern **/*. Then list everything they returned.",
        mode="read_only_agent",
        folder=str(folder),
    )
    seen = await smoke.finished(run)
    results = {name: text for name, text in smoke.tool_calls(run) if name in ("Grep", "Glob")}
    assert seen["state"] == "done" and set(results) == {"Grep", "Glob"}, (seen, results)
    for name, text in results.items():
        assert "notes.txt" in text, (name, text)
        assert "hidden-thread" not in text and "ZEBRA-IN-LOG" not in text, (name, text)
    print(f"4. log/ not shown: {json.dumps(results)}")


CHECKS = (
    shell_child_dies,
    subagent_answers,
    only_the_picks_load,
    only_the_picked_mcp_tool,
    the_unpicked_tool_is_refused,
    log_folder_is_hidden,
)


async def main(names: list[str]) -> int:
    """Run the named checks (none named: all) against one daemon; 0 when they all pass."""
    checks = [check for check in CHECKS if not names or check.__name__ in names]
    if len(checks) < len(set(names)):
        print(f"unknown check; there are: {', '.join(check.__name__ for check in CHECKS)}")
        return 2
    failed, skipped = [], []
    with tempfile.TemporaryDirectory(prefix="room-smoke-", ignore_cleanup_errors=True) as temp:
        async with harness.serving(Path(temp), ROOM, MODEL, MAX_S) as smoke:
            for check in checks:
                began = time.monotonic()
                try:
                    await check(smoke)
                except NotExercised as error:
                    skipped.append(check.__name__)
                    print(f"NOT EXERCISED {check.__name__}: {error}")
                except Exception as error:
                    failed.append(check.__name__)
                    print(f"FAILED {check.__name__}: {error!r}")
                print(f"   ({time.monotonic() - began:.1f} s)")
        harness.remove_transcripts(Path(temp).name)
    left = [p.pid for p in psutil.Process(os.getpid()).children(recursive=True) if p.is_running()]
    print(f"child processes left: {left}")
    for words, checks_named in (("FAILED", failed), ("NOT EXERCISED", skipped)):
        if checks_named:
            print(f"{words}: {', '.join(checks_named)}")
    if not failed and not skipped:
        print(f"PASS ({len(checks)} of {len(CHECKS)} checks run)")
    return 1 if failed or skipped else 0


if __name__ == "__main__":
    # Text the model quotes may not fit the console's code page.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(asyncio.run(main(sys.argv[1:])))
