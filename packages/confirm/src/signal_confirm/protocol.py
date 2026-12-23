"""What the parent sends a dialog child on stdin and what the child prints back.

The Allow/Deny child reads a DialogRequest and prints a token. The choose
child reads a ChooseRequest and prints one JSON object: {"option": <index>},
{"other": <text>} or {} for skipped. Both sides validate through these
classes, so a bad request is refused before any window appears.
"""

import json
import math
from dataclasses import asdict, dataclass

# The child prints exactly one of these on stdout; anything else means deny.
ALLOW_TOKEN = "allow"
DENY_TOKEN = "deny"
# Upper bound for both timings, so a bad caller can't park a dialog on screen for days.
MAX_SECONDS = 3600.0
# The choose child's answer keys: a listed option's index, or the typed Other text.
OPTION_KEY = "option"
OTHER_KEY = "other"
# Enough for any real question's choices; more wouldn't fit on screen as buttons.
MAX_OPTIONS = 10
# The typed Other answer's cap: room for a sentence of the owner's own, not a pasted document.
MAX_OTHER_CHARS = 500


@dataclass(frozen=True)
class DialogRequest:
    """One Allow/Deny question.

    Attributes:
        title: Window title (untrusted; the dialog sanitizes it).
        message: Body text, lines separated by "\\n" (untrusted; sanitized too).
        timeout_s: Seconds after which the dialog denies by itself.
        arm_delay_s: Seconds Allow stays disabled after the window appears.

    Raises:
        TypeError: If a field has the wrong type.
        ValueError: If a timing is not finite or is outside 0..MAX_SECONDS.
    """

    title: str
    message: str
    timeout_s: float
    arm_delay_s: float

    def __post_init__(self) -> None:
        """Validate the fields (see the class docstring for what is raised)."""
        if not isinstance(self.title, str) or not isinstance(self.message, str):
            raise TypeError("title and message must be strings")
        _check_seconds("timeout_s", self.timeout_s)
        _check_seconds("arm_delay_s", self.arm_delay_s)

    def to_json(self) -> bytes:
        """Encode for the child's stdin (ASCII-only JSON)."""
        return json.dumps(asdict(self)).encode("ascii")

    @classmethod
    def from_json(cls, raw: bytes) -> "DialogRequest":
        """Decode and validate what the parent sent.

        Raises:
            ValueError: If `raw` isn't a JSON object or a timing is invalid.
            TypeError: If fields are missing, unknown or of the wrong type.
        """
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("the request must be a JSON object")
        return cls(**data)


@dataclass(frozen=True)
class ChooseRequest:
    """One question with listed options and, optionally, a typed Other answer.

    Attributes:
        title: Window title (untrusted; the dialog sanitizes it).
        question: The question, lines separated by "\\n" (untrusted; sanitized too).
        options: The option labels, 1 to MAX_OPTIONS of them (untrusted; sanitized).
        recommended: The label shown as recommended, or None. Must be one of options.
        allow_other: Whether the owner may type an answer of their own.
        timeout_s: Seconds after which the dialog closes as skipped.
        arm_delay_s: Seconds the answer buttons stay disabled after the window appears.

    Raises:
        TypeError: If a field has the wrong type.
        ValueError: If options is empty or too long, recommended isn't listed, or a
            timing is invalid.
    """

    title: str
    question: str
    options: tuple[str, ...]
    recommended: str | None
    allow_other: bool
    timeout_s: float
    arm_delay_s: float

    def __post_init__(self) -> None:
        """Validate the fields (see the class docstring for what is raised)."""
        if not isinstance(self.title, str) or not isinstance(self.question, str):
            raise TypeError("title and question must be strings")
        if not isinstance(self.options, tuple) or not all(
            isinstance(option, str) for option in self.options
        ):
            raise TypeError("options must be a tuple of strings")
        if not 1 <= len(self.options) <= MAX_OPTIONS:
            raise ValueError(f"there must be 1 to {MAX_OPTIONS} options")
        if self.recommended is not None and self.recommended not in self.options:
            raise ValueError("recommended must be one of the options")
        if not isinstance(self.allow_other, bool):
            raise TypeError("allow_other must be a bool")
        _check_seconds("timeout_s", self.timeout_s)
        _check_seconds("arm_delay_s", self.arm_delay_s)

    def to_json(self) -> bytes:
        """Encode for the child's stdin (ASCII-only JSON)."""
        return json.dumps(asdict(self)).encode("ascii")

    @classmethod
    def from_json(cls, raw: bytes) -> "ChooseRequest":
        """Decode and validate what the parent sent.

        Raises:
            ValueError: If `raw` isn't a JSON object, or a field is invalid.
            TypeError: If fields are missing, unknown or of the wrong type.
        """
        data = json.loads(raw)
        if not isinstance(data, dict) or not isinstance(data.get("options"), list):
            raise ValueError("the request must be a JSON object with an options list")
        return cls(**{**data, "options": tuple(data["options"])})


def _check_seconds(name: str, value: object) -> None:
    """Raise unless `value` is a finite number of seconds in 0..MAX_SECONDS."""
    # bool is an int subclass, but True seconds is a bug, not a timing.
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"{name} must be a number")
    if not math.isfinite(value) or not 0 <= value <= MAX_SECONDS:
        raise ValueError(f"{name} must be between 0 and {MAX_SECONDS:.0f} seconds")
