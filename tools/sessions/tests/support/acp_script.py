"""What one seed of the random turn test has the fake agent do: rounds of steps."""

import random

STRAY = "stray"  # Text that must never reach Signal.


class Script:
    """One seed's choices."""

    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.keys: list[str] = []
        self.turn = 0

    def ask(self) -> dict:
        rng = self.rng
        if self.keys and rng.random() < 0.08:
            key = rng.choice(self.keys)  # A repeated request id.
        else:
            key = f"k{len(self.keys)}"
            self.keys.append(key)
        given = {"key": key, "turn": self.turn}
        ask = {"id": key, "call": {"toolCallId": key, "title": "Bash", "rawInput": given}}
        if rng.random() < 0.08:
            ask["session"] = "ses_other"
        if rng.random() < 0.08:
            ask["options"] = rng.choice(
                [[], "junk", [{"optionId": "always", "kind": "allow_always"}]]
            )
        return ask

    def step(self) -> dict:
        rng = self.rng
        kinds = {
            "say": 6,
            "tool": 2,
            "ask": 8,
            "question": 3,
            "overrun": 3,
            "child": 1,
            "retry": 2,
            "other": 1,
            "sleep": 1,
            "compaction": 1,
        }
        kind = rng.choices(list(kinds), list(kinds.values()))[0]
        values = {
            "say": lambda: "text ",
            "tool": lambda: f"c{rng.randrange(1000)}",
            "ask": lambda: [self.ask() for _ in range(rng.choice((1, 1, 2)))],
            "question": lambda: True,
            "overrun": lambda: rng.choices(("marked", "unmarked", "nopid"), (6, 1, 1))[0],
            "child": lambda: rng.choice(("plain", "setsid")),
            "retry": lambda: rng.choice((1, 2, 3, 5)),
            "other": lambda: STRAY,
            "sleep": lambda: rng.choice((0.01, 0.05)),
            "compaction": lambda: rng.choice(("completed", "failed", None)),
        }
        return {kind: values[kind]()}

    def last(self) -> list[dict]:
        """How a round ends."""
        rng = self.rng
        kind = rng.choices(
            ("none", "reply", "error", "exit", "broken", "cancel", "after"),
            (10, 4, 1, 1, 1, 2, 3),
        )[0]
        if kind == "none":
            return []
        if kind == "reply":
            return [{"reply": rng.choice(("end_turn", "cancelled", "max_tokens"))}]
        if kind == "after":
            after = [{"say": STRAY}, {"tool": "late"}]
            if rng.random() < 0.5:
                after.append({"ask": [self.ask()]})
            return [{"after": after}]
        value = {"error": "boom", "exit": 3, "broken": True, "cancel": True}[kind]
        return [{kind: value}]

    def rounds(self) -> list[list[dict]]:
        return [self.round() for _ in range(self.rng.choice((1, 1, 2, 3, 5)))]

    def round(self) -> list[dict]:
        steps = [self.step() for _ in range(self.rng.randrange(4))]
        ending = self.last()
        if ending and "after" in ending[0]:
            # An overrun brings a follow-up at once, and then the later work is inside a turn.
            steps = [step for step in steps if "overrun" not in step]
        return steps + ending

    def start(self) -> dict:
        if self.rng.random() < 0.1:
            return {"deaf": True}
        if self.rng.random() < 0.05:
            methods = ("initialize", "session/new", "session/set_config_option")
            return {"hang": [self.rng.choice(methods)]}
        return {}
