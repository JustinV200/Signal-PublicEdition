"""Model-facing text for report_progress, how a manager shows its job's progress (spec 9)."""

REPORT_PROGRESS = """Report how far along your job is. The console's Tasks page and the
whiteboard grid show it, so update it when a meaningful step finishes, not every turn.

Args:
    pct: Rough percent done, 0 to 100. 100 marks the job done.
    next: Your next step in one line (at most 140 chars); "" clears it.
    id: Main only: the manager whose progress to set (from list_tree). Everyone else reports
        for themselves and must leave it "".
    needs_owner: True when you can't go on without the owner and no approval or question is
        already waiting. Say what you need in your reply, and in short in next. It shows on the
        console, and main is told once. Keep it true in later reports while you still need them:
        a report without it clears it, and so does the owner's next message.

Returns JSON status of the agent."""
