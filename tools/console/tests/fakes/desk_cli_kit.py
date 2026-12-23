"""A fake command line for the desk providers: canned answers keyed by the end of the argv.

`FakeCli(monkeypatch, *modules)` patches `run_tool_cli` in each module (no subprocess runs).
`answer(("books", "--json"), stdout=..., code=0)` sets what a command whose argv ends with
those words prints; an unanswered command fails the test. `calls` lists every argv run.
"""

from signal_console.server.tool_pages.frame import CliResult, ToolReadError


class FakeCli:
    """Canned `run_tool_cli` answers and a record of what was run."""

    def __init__(self, monkeypatch, *modules) -> None:
        self.calls: list[list[str]] = []
        self.stdins: list[str | None] = []  # what each call was sent on stdin
        self.options: list[dict[str, object]] = []  # each call's other keyword arguments
        self._answers: dict[tuple[str, ...], CliResult | ToolReadError] = {}
        for module in modules:
            monkeypatch.setattr(module, "run_tool_cli", self._run)

    def answer(self, suffix: tuple[str, ...], stdout="", code=0, stderr="") -> None:
        """What a command ending with `suffix` prints."""
        self._answers[suffix] = CliResult(code, stdout, stderr)

    def fail(self, suffix: tuple[str, ...], words: str) -> None:
        """Make a command ending with `suffix` raise ToolReadError (a timeout, say)."""
        self._answers[suffix] = ToolReadError(words)

    def count(self, suffix: tuple[str, ...]) -> int:
        """How many times a command ending with `suffix` ran."""
        return sum(tuple(argv[-len(suffix) :]) == suffix for argv in self.calls)

    async def _run(
        self, argv, cwd=None, timeout_s=None, is_background=False, stdin_text=None, **options
    ):
        self.calls.append(list(argv))
        self.options.append(options)
        self.stdins.append(stdin_text)
        for suffix, answer in self._answers.items():
            if tuple(argv[-len(suffix) :]) == suffix:
                if isinstance(answer, ToolReadError):
                    raise answer
                return answer
        raise AssertionError(f"no canned answer for {argv}")
