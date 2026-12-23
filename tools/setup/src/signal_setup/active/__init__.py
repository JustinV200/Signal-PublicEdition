"""Active: each tool's on/off switch, kept and enforced by setup (M2 plan, D3 and D4).

Public API: Request, Outcome and switch (switch.py), run_active (the `setup active`
command, command.py) and inactive_tools (which tools are off, state.py).
"""

from signal_setup.active.command import run_active
from signal_setup.active.state import inactive_tools
from signal_setup.active.switch import Outcome, Request, switch

__all__ = ["Outcome", "Request", "inactive_tools", "run_active", "switch"]
