"""The caps a skill import must stay within, and the refusals the import raises (spec 7.5a).

Every refusal carries its reason in words for the page; `payload()` is the JSON body the
skill routes answer with.
"""

from typing import Any

# A skill is a handful of text files; these caps keep a hostile folder or repo from
# filling the disk or the review page (every file is held in memory while it's hashed).
MAX_TOTAL_BYTES = 5 * 1024 * 1024
MAX_FILE_COUNT = 300
# How long a git clone may take before it's stopped and the import refused.
GIT_TIMEOUT_S = 120.0
# Said wherever a path is over what Windows opens without long path support.
PATH_TOO_LONG = (
    "A path in this skill is too long for Windows, so nothing was saved. "
    "Shorten its folder and file names."
)


class ImportRefused(Exception):  # noqa: N818 (names the outcome the page shows)
    """An import, review or Approve was refused; the message says why in words."""

    def payload(self) -> dict[str, Any]:
        """The JSON body the routes answer with."""
        return {"error": str(self)}


class NameClash(ImportRefused):
    """The import needs another name; `can_replace` says whether replacing is offered.

    `is_taken` is False when the name itself can't be installed; `name` is then a
    suggested one.

    Replacing is offered only for the user's own installed skill of that name (a
    re-import) or an import already waiting for approval; any other clash must be renamed.
    """

    def __init__(
        self, message: str, name: str, *, can_replace: bool, is_taken: bool = True
    ) -> None:
        super().__init__(message)
        self.name = name
        self.can_replace = can_replace
        self.is_taken = is_taken

    def payload(self) -> dict[str, Any]:
        """`{error, clash: {name, canReplace}}`, with `isTaken: false` when not taken."""
        clash = {"name": self.name, "canReplace": self.can_replace}
        if not self.is_taken:
            clash["isTaken"] = False
        return {**super().payload(), "clash": clash}


def taken_clash(name: str) -> NameClash:
    """The refusal for a name the user's skill or a waiting import already has."""
    return NameClash(
        f"'{name}' is already one of your skills or under Not approved. "
        "Rename the import, or replace it.",
        name,
        can_replace=True,
    )


class ChangedSinceReview(ImportRefused):
    """A pending file changed after the review opened; `review` is the fresh review to show."""

    def __init__(self, review: dict[str, Any]) -> None:
        super().__init__("The skill changed since you reviewed it. Review it again before Approve.")
        self.review = review

    def payload(self) -> dict[str, Any]:
        """`{error, review}`: the page shows the review again."""
        return {**super().payload(), "review": self.review}
