"""The constants, the offer shape and the wire-argument parsers of WIP bundles.

Part of code/bundle. An offer names a repo, the one commit to fetch and the commit it sits on;
it never names a ref or a member, because the receiver takes both from its own state (the link
and the authenticated sender).
"""

from dataclasses import dataclass
from typing import Any

from signal_rooms.checks import check_object, hex_field, int_field, text_field

MAX_BUNDLE_BYTES = 50 * 1024 * 1024
CHUNK_BYTES = 512 * 1024  # a b64 reply is about 700 KB, under the 1 MiB frame
OFFER_METHOD = "wip_offer"
CHUNK_METHOD = "wip_chunk"
WIP_MODE = "full_trust"  # both sides need at least this mode

# A git commit id: sha1 is 40 hex, sha256 is 64.
COMMIT_ID = text_field(64, r"[0-9a-f]{40}([0-9a-f]{24})?")
_REPO_ID = hex_field(16)


class BundleError(RuntimeError):
    """A bundle can't be made, checked or stored (message in words)."""


@dataclass(frozen=True)
class Offer:
    """One bundle on offer: the repo, its one commit, that commit's parent, size and sha256."""

    repo: str
    commit: str
    base: str
    size: int
    sha256: str

    def to_args(self) -> dict[str, Any]:
        """The `wip_offer` rpc args."""
        return {
            "repo": self.repo,
            "commit": self.commit,
            "base": self.base,
            "size": self.size,
            "sha256": self.sha256,
        }


def parse_offer(args: object) -> Offer:
    """Check `wip_offer` args (exact keys) and build the Offer.

    Raises:
        CheckError: a missing, extra or malformed field (a ValueError).
        ValueError: `commit` equals `base`.
    """
    fields = check_object(
        args,
        {
            "repo": _REPO_ID,
            "commit": COMMIT_ID,
            "base": COMMIT_ID,
            "size": int_field(1, MAX_BUNDLE_BYTES),
            "sha256": hex_field(64),
        },
        what="wip_offer",
    )
    if fields["commit"] == fields["base"]:
        raise ValueError("the commit can't be its own base")
    return Offer(**fields)


def parse_chunk_ask(args: object) -> tuple[str, str, int, int]:
    """Check `wip_chunk` args; returns (repo id, commit, offset, length).

    Raises:
        CheckError: a missing, extra or malformed field (a ValueError).
    """
    fields = check_object(
        args,
        {
            "repo": _REPO_ID,
            "commit": COMMIT_ID,
            "offset": int_field(),
            "length": int_field(1, CHUNK_BYTES),
        },
        what="wip_chunk",
    )
    return fields["repo"], fields["commit"], fields["offset"], fields["length"]
