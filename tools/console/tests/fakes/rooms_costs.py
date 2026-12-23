"""What each spoiled reply may cost the page: the tables test_checked.py checks against.

A name is `read.field` (named in `unchecked`), `read.part` or `read` (failed). The reads are
test_checked.py's READS. A place is keys only, without list positions: `rooms.peers.online`.
"""

from fakes.rooms_samples import ROOM

# What a failed read costs: `read.field` is named in `unchecked`, `read.part` or `read` failed.
LOST = {
    "/admin/log": "room.history",
    "/admin/opt_in/summary": "opt_in",
    "/admin/preview": "preview",
    "/admin/view": "room list.rooms.mode list.rooms.role list.rooms.members list.rooms.standing",
    "/agent/access": "list.rooms.fullAuto room.head.fullAuto room.agent room.settings.access",
    "/agent/status": "room.agent",
    "/agent/tools": "tools",
    "/chat/list": "thread agent_thread list.rooms.lastActivity",
    "/code/repos/list": "room.code",
    "/code/share/pending": "list.rooms.sharesWaiting room.head.sharesWaiting room.shares",
    "/code/share/setting": "room.settings.fileSharing",
    "/code/work": "room.code.work room.code.warnings",
    "/dm/list": "list.dms list.dmRequests",
    "/events/list": "room.code.warnings",
    "/events/unread": "list.unread list.rooms.unread",
    "/files/deletes": "room.files.heldDeletes",
    "/files/list": "room.files room.code.sharedFiles",
    "/join/codes": "room.codes",
    "/join/invite/people": "invitable",
    "/join/invite/suggestions": "room.head.suggestions",
    "/join/invites": "list.invites",
    "/join/requests": "list.toVote list.rooms.toVote room.head.requests room.members.pending",
    "/join/status": "join list.joining.stage list.joining.votesLeft",
    "/join/summary": "summary",
    "/links": "advanced.links",
    "/member_relay/show": "room.settings.relay",
    "/presence/settings": "settings",
    "/presence/view": "list.rooms.online room.head.online room.members.online thread.seen"
    " agent_thread.seen advanced.links",
    "/report/list": "room.reports",
    "/report/mine": "room.settings.optIn",
    "/rooms/list": "list room.head.folder room.files.folder advanced.roomsFolder advanced.links",
    "/skills/list": "room.skills",
    "/skills/review": "skill",
    "/status": "settings advanced",
    "/sync/status": "list.rooms.standing room.head.standing room.head.lastSynced room.head.syncing",
}
# No such route yet: what still can't be checked. Routes that aren't here cost what LOST says.
NO_ROUTE = {
    "/rooms/list": "room",  # rooms.json stands in, and the test has none: no such room
    "/agent/access": "room.agent",
    "/code/share/pending": "room.shares",
    "/code/share/setting": "",
    "/code/work": "",
    "/dm/list": "",
    "/files/deletes": "",
    "/join/invite/suggestions": "",
    "/join/requests": "",
    "/links": "",
    "/member_relay/show": "",
    "/report/mine": "",
}
# One odd part of a reply that costs less than all of it: in a list of members' own text, a row.
PARTLY = {
    "/files/list": "room.files.rows room.code.sharedFiles",
    "/report/list": "room.reports.reports",
    "/skills/list": "room.skills.skills",
    "/admin/view": "room.settings.payer",
    "/rooms/list": "list.rooms list.joining list.toVote list.unread room.head.folder"
    " room.files.folder advanced.roomsFolder advanced.links",
}
# rooms/shapes refuses one that isn't told whole (test_told.py).
APPROVALS = {"/admin/opt_in/summary", "/admin/preview", "/join/summary", "/skills/review"}
# Fields that say so themselves: without a name the page shows a short key or "someone", and
# without presence a member's `online` is null, which `room.members.online` names.
SAYS_SO = {
    "/admin/view": {
        "thread.messages",
        "thread.seen",
        "agent_thread.messages",
        "agent_thread.seen",
        "skill",
        "preview",
    },
    "/presence/view": {"room.members.members"},
}
# Places whose loss shows as missing on the page (a blank name or text, no time), and a null that
# honestly means none: `=null`. Everything else has to fail the read.
SHOWN = {
    "/admin/log": "rows.op rows.fingerprint rows.ts",
    "/admin/view": (
        "name you.can.kick_members=gone you.can.grants=gone you.can.settings=gone "
        "you.can.clear=gone members.fingerprint members.name kicked.fingerprint kicked.name "
        "kicked.label kicked.label_text settings.model settings.payer=gone settings.payer=null"
    ),
    "/agent/access": "contributing",
    "/agent/status": (
        "payer=null asks.since asks.run thread_pct last_compact=null last_clear=null "
        "last_error=null"
    ),
    "/chat/list": (
        "messages.hash messages.author messages.ts messages.kind messages.text messages.mine "
        "next=null"
    ),
    "/code/repos/list": "repos.remote repos.rules.shared",
    "/code/share/pending": "pending.repo pending.branch pending.agent pending.why pending.asked_at",
    "/code/work": (
        "mine.at mine.next_at=wrong mine.skipped=wrong peers.at peers.ref intents.branch "
        "intents.task intents.since warnings.branch warnings.who=null"
    ),
    "/dm/list": "dms.name=null dms.files_folder=null requests.name requests.room.name",
    "/events/list": "events.who=null events.who_name",
    "/events/unread": f"rooms.{ROOM}=gone",
    "/files/list": "rows.author rows.version rows.synced_at rows.agent last_synced=null",
    "/join/codes": (
        "codes.author.fingerprint codes.author.name codes.author.role codes.author.label "
        "codes.author.label_text codes.expires codes.public"
    ),
    "/join/invite/people": "people.name people.fingerprint people.via_room_name",
    "/join/invite/suggestions": (
        "suggestions.by.fingerprint suggestions.by.name suggestions.by.label "
        "suggestions.by.label_text suggestions.by.role suggestions.invitee.name "
        "suggestions.invitee.role suggestions.ts"
    ),
    "/join/invites": (
        "invites.room_name invites.create invites.create.body invites.create.body.mode=gone "
        "invites.create.body.mode=null invites.expires invites.inviter.name"
    ),
    "/join/requests": (
        "requests.joiner.name requests.joiner.role requests.waiting_on.role "
        "requests.approved.fingerprint requests.approved.name "
        "requests.approved.role requests.approved.label requests.approved.label_text "
        "requests.waiting_on.fingerprint requests.waiting_on.name requests.waiting_on.label "
        "requests.waiting_on.label_text"
    ),
    "/join/status": (
        "name votes=null votes.approved.fingerprint votes.approved.name votes.approved.role "
        "votes.approved.label votes.approved.label_text votes.waiting_on.fingerprint "
        "votes.waiting_on.name votes.waiting_on.role votes.waiting_on.label "
        "votes.waiting_on.label_text unknown_members.name unknown_members.role text"
    ),
    "/links": "links.name links.path links.relay=wrong links.rtt_ms",
    "/member_relay/show": "url=null error=null",
    "/presence/view": "members.name",
    "/report/list": (
        "reports.fingerprint reports.name reports.at reports.report.tools.name "
        "reports.report.computer.os reports.report.computer.gpus.vram_gb "
        "reports.report.claude.plan reports.report.claude.weekly_left_pct"
    ),
    "/report/mine": (
        "report=null report.opt_in.information=gone opt_in.files.size opt_in.information=null "
        "opt_in.scripts.about"
    ),
    "/rooms/list": "rooms.folder=null rooms.last_activity=wrong",
    "/skills/list": "reason=wrong skills.description skills.problem=wrong",
    "/sync/status": "rooms.peers.last_pull_ok=null",
}

# Places whose loss must fail the read though the page above would look the same without them:
# there they say nothing special, in another room they'd say it ended or a skill was refused.
QUIET_HERE = {
    "/admin/view": "own_status ended",
    "/code/work": "mine.skipped=gone",
    "/events/list": "more",
    "/join/requests": "requests.you_can_override",
    "/presence/view": "members.last_seen=gone",
    "/skills/list": "skills.problem=gone",
    "/status": "relays.mode",
    "/sync/status": "rooms.own_status",
}
