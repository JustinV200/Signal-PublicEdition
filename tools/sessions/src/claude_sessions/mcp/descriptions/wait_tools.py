"""Model-facing text for wait_for and cancel_wait: an agent waits on something (spec 7.18)."""

WAIT_FOR = """Wait on something without staying busy: the scheduler sends you a message when
it happens, and you end your turn now. Use it when the owner (or your job) says to check back
later or to tell them when something happens ("check back in an hour", "tell me when the PR
merges"), instead of sleeping or polling inside a turn.

Give exactly one of:
    in_minutes: Check back once after this many minutes (1 to 43200).
    trigger: A scheduler trigger object, for a set time or an event. Time:
        {"kind": "time", "schedule": "once", "at": "2026-12-20T08:00"} (local time).
        Event triggers (a mail, a text, a PR's state) use the scheduler's event trigger
        objects; a kind it doesn't know is refused with the kinds it has.

Args:
    what: What you're waiting for, in words (at most 300 chars). It comes back to you as the
        message when the wait fires, so write it so you'll know what to do then.

A wait fires once, then ends. Your open waits show in list_tree; removing you ends them. It's
refused, with the reason, while the scheduler is off or not set up: then tell whoever asked.

Returns JSON {id, agent, what, since, next_check, item_id}; next_check is when a time wait
fires (null for an event)."""

CANCEL_WAIT = """End one of your open waits before it fires (its id is from wait_for or
list_tree). Main may cancel any agent's wait; everyone else only their own.

Args:
    wait_id: The wait's id ("w-" and 8 hex digits).

Returns JSON of the cancelled wait."""
