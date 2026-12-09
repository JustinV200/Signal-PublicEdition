"""Each preset's trading stance: how eager its decider is, and what its reviewer judges by.

All books share one decider and reviewer prompt; this paragraph is the only part that
differs by preset, so the aggressive book isn't as timid as the conservative one. Code
limits (preset knobs, hard risk limits) are enforced separately and don't change here.
"""

from dataclasses import replace
from types import MappingProxyType

from trading_desk.agents.decider.call import RoleSpec

# A custom book's knobs are laid over balanced (config/books.py), so it trades like one;
# an unknown name falls back the same way.
FALLBACK_PRESET = "balanced"

STANCES: MappingProxyType[str, str] = MappingProxyType(
    {
        "conservative": (
            "This book is conservative. Take only clear edges with a concrete catalyst "
            "behind them. Passing is the normal answer."
        ),
        "balanced": (
            "This book is balanced. Take well-reasoned setups, news-driven or not: a strong "
            "watcher ranking with momentum or trend behind it, or a sound research idea, "
            "sized sensibly. Pass when nothing is reasonable."
        ),
        "aggressive": (
            "This book is aggressive: it is expected to be invested and active. Take "
            "momentum, technical and watcher-ranking setups and reasonable research ideas, "
            "sized within its limits. Passing all day should be rare and needs a reason. "
            "Never chase news that is already priced in: a news-driven entry still needs "
            "its priced_in."
        ),
    }
)


def stance_for(preset: str) -> str:
    """The stance paragraph for a book's preset name (custom or unknown -> balanced)."""
    return STANCES.get(preset, STANCES[FALLBACK_PRESET])


def with_stance(spec: RoleSpec, stance_text: str) -> RoleSpec:
    """spec with stance_text appended to its system prompt as its own paragraph.

    Args:
        spec: A role's fixed spec (decider or reviewer).
        stance_text: The paragraph to add; "" leaves spec unchanged.
    """
    if not stance_text:
        return spec
    return replace(spec, system_prompt=f"{spec.system_prompt}\n{stance_text}")
