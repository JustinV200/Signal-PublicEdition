"""trading_desk.agents: every model call the desk makes (triage, decider, reviewer, research).

Import from the subpackages' entry points: runtime (one model call, usage-out detection,
decision log), context (the decider's input pack), decider, review (the day reviewer and
the reviewed-decision loop), execution (placing reviewed trades, usage-out closes) and reasoning
(stored readable reasoning, the one-time backfill).
"""
