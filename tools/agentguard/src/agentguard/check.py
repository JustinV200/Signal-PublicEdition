"""Setup check: the guard denies a model-less general-purpose call and allows one with a model.

Run as `python -I -m agentguard.check`; exits 0 when the hook logic works, 1 otherwise.
"""

import sys

from agentguard.hook import model_problem


def main() -> int:
    """Return 0 if the guard behaves, else print what's wrong and return 1."""
    if model_problem({"subagent_type": "general-purpose"}) is None:
        print("agentguard: a general-purpose call with no model was not denied")
        return 1
    if model_problem({"subagent_type": "general-purpose", "model": "sonnet"}) is not None:
        print("agentguard: a call with a model was denied")
        return 1
    if model_problem({"subagent_type": "general-purpose", "model": "opus"}, "sonnet") is None:
        print("agentguard: a model above the ceiling was not denied")
        return 1
    print("agentguard: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
