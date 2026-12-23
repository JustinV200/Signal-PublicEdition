"""The jobhunt questions client: exit codes map to errors, and bad input never reaches the CLI."""

import json

import pytest

from signal_console.server.tool_pages.desk.jobhunt import questions_cli, settings_cli
from signal_console.server.tool_pages.frame import CliResult, ToolReadError

QID = "q-0123456789"
URL = "https://jobs.example.test/apply/1"
VIEW = {"questions": [], "retry": []}
CONFLICT = {"conflict": {"id": QID, "old": "- old line", "new": "- new line"}}


@pytest.fixture
def cli(monkeypatch):
    """Stands in for `run_tool_cli`: one canned reply for any command, and every argv run."""
    state = {"reply": CliResult(0, json.dumps(VIEW), ""), "calls": []}

    async def run(argv, cwd=None, timeout_s=None, **_):
        state["calls"].append(list(argv))
        return state["reply"]

    monkeypatch.setattr(settings_cli, "run_tool_cli", run)
    return state


def _reply(cli, code: int, stdout: str = "", stderr: str = "") -> None:
    cli["reply"] = CliResult(code, stdout, stderr)


async def test_list_answer_and_skip_pass_the_view_through(cli):
    assert await questions_cli.read_questions() == VIEW
    assert await questions_cli.answer_question(QID, "-x", True) == VIEW
    assert await questions_cli.skip_application(URL) == VIEW
    assert await questions_cli.answer_question(QID, "yes", False, from_home=True) == VIEW

    calls = (call[call.index("questions") :] for call in cli["calls"])
    listed, answered, skipped, from_home = calls
    assert from_home == ["questions", "answer", f"--id={QID}", "--value=yes", "--from-home"]
    assert listed == ["questions", "list", "--json"]
    # A value that starts with "-" stays one --value=... argument, never a flag.
    assert answered == ["questions", "answer", f"--id={QID}", "--value=-x", "--replace"]
    assert skipped == ["questions", "skip", f"--url={URL}"]


@pytest.mark.parametrize(
    ("code", "stdout", "stderr", "error", "words"),
    [
        (3, json.dumps(CONFLICT), "jobhunt: differs", questions_cli.AnswerConflict, "different"),
        (1, "", "jobhunt: answer yes or no", settings_cli.SettingsRefused, "answer yes or no"),
        (0, "not json", "", ToolReadError, "can't read"),
        (3, "not json", "", ToolReadError, "conflict"),
        (2, "", "jobhunt: usage", ToolReadError, "usage"),
    ],
)
async def test_answer_exit_codes(cli, code, stdout, stderr, error, words):
    _reply(cli, code, stdout, stderr)

    with pytest.raises(error, match=words) as caught:
        await questions_cli.answer_question(QID, "yes", False)

    if error is questions_cli.AnswerConflict:
        found = (caught.value.qid, caught.value.old, caught.value.new)
        assert found == (QID, "- old line", "- new line")


@pytest.mark.parametrize(
    "call",
    [
        ("answer_question", "q-12345", "yes", False),
        ("answer_question", "q-0123456789; rm", "yes", False),
        ("answer_question", QID, "x" * 1001, False),
        ("answer_question", QID, "", False),
        ("answer_question", QID, "a\x00b", False),
        ("answer_question", QID, "yes", "true"),
        ("answer_question", QID, "yes", False, "yes"),
        ("answer_question", QID, 5, False),
        ("skip_application", "javascript:alert(1)"),
        ("skip_application", "https://x.test/a b"),
        ("skip_application", "https://x.test/" + "a" * 500),
        ("skip_application", None),
    ],
)
async def test_bad_input_makes_no_cli_call(cli, call):
    with pytest.raises(ValueError):
        await getattr(questions_cli, call[0])(*call[1:])

    assert cli["calls"] == []
