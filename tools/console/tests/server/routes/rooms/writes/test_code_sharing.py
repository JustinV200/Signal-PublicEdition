"""Linking a repo and changing its rules: what the dialog says, and what never goes without it."""

import pytest
from fakes.rooms_room import (
    FINGERPRINTS,
    JO_KEY,
    OWN_KEY,
    PRIYA_KEY,
    ROOM,
    SAM_KEY,
    admin_view,
    member,
)

HERE = f"/api/rooms/{ROOM}"
LINK, RULES_PATH, REPOS = "/code/repos/link", "/code/repos/rules", "/code/repos/list"
REPO = "0f" * 8
NARROW = "Screenshot 3.04\u202fPM"
RULES = {"branches": None, "folders": ["src"], "exclude": ["my  secrets/", NARROW]}
BUILTIN = [".env*", "*.pem"]
FULL_LINES = [
    "2 Full trust members get your work in it about every 3 minutes, and so does anyone who "
    "joins later.",
    "That is your commits, uncommitted changes and new files git doesn't ignore.",
    "Agents of members at Secure or Full trust can also ask about it without asking you, and an "
    "answer can quote your code.",
]
ALONE_LINES = [
    "Nobody gets your work yet: anyone who moves up to Full trust or joins later does, about "
    "every 3 minutes.",
    *FULL_LINES[1:],
]
SECURE_LINES = [
    "Your files aren't sent, but members' agents can ask about this repo without asking you.",
    "This PC's Claude answers from its files, and an answer can quote your code.",
]


def view(own_mode: str = "full_trust", joined: str | None = None, others: str = "full_trust"):
    """The room is Full trust; `own_mode` is what you run at in it, `others` the rest."""
    members = [member(SAM_KEY, "owner", mode=others), member(OWN_KEY, mode=own_mode)]
    members.append(member(JO_KEY, mode=others))
    if joined:
        members.append(member(joined))
    return admin_view(members=members)


def linked(**rules):
    saved = {"shared": True, **RULES, "builtin_exclude": BUILTIN, **rules}
    return {"id": REPO, "path": "C:\\code\\a", "rules": saved}


@pytest.fixture
def room(rooms_daemon):
    rooms_daemon.answer("/admin/view", view())
    rooms_daemon.answer(REPOS, {"repos": [linked()]})
    rooms_daemon.answer(LINK, {"repo": linked()})
    rooms_daemon.answer(RULES_PATH, {"repo": linked()})
    return rooms_daemon


@pytest.fixture
def repo(tmp_path):
    """A repo's top folder, a folder inside it, and a worktree of it."""
    (tmp_path / "top" / ".git").mkdir(parents=True)
    (tmp_path / "top" / ".git" / "HEAD").write_text("ref: refs/heads/main")
    (tmp_path / "top" / "notes" / ".git").mkdir(parents=True)  # empty: git looks above it
    (tmp_path / "tree").mkdir()
    (tmp_path / "tree" / ".git").write_text("gitdir: elsewhere")
    return tmp_path


async def post(page, tail, body):
    reply = await page.post(f"{HERE}/{tail}", body)
    return reply.status, await reply.json()


def writes(daemon):
    return daemon.bodies(LINK) + daemon.bodies(RULES_PATH)


@pytest.mark.parametrize(
    ("seen", "folder", "lines", "never"),
    [
        (view(), "top", [*FULL_LINES, "Every branch and folder, except"], "aren't sent"),
        (view(others="secure"), "tree", ALONE_LINES, "0 Full trust"),  # the mixed room
        (view("secure"), "top", [*SECURE_LINES, "Every branch and folder"], "every 3 minutes"),
    ],
    ids=["full trust", "others at secure", "secure"],
)
async def test_a_link_says_what_goes_and_sends_on_allow(
    rooms_page, room, repo, seen, folder, lines, never
):
    room.answer("/admin/view", seen)
    rooms_page.confirm.answers = [True]
    path = str(repo / folder)
    status, got = await post(rooms_page, "repo-link", {"path": path})
    assert (status, got["repo"]["id"]) == (200, REPO), got
    assert room.bodies(LINK) == [{"room": ROOM, "path": path}]
    ((title, message),) = rooms_page.confirm.dialogs
    assert title == "Share this repo's work with the room?"
    assert all(line in message for line in lines), message
    assert never not in message and f'Folder: "{path}"' in message


@pytest.mark.parametrize(
    ("folder", "mode", "words"),
    [
        ("top/notes", "full_trust", "Pick the repo's top folder (the one with .git in it)."),
        ("nowhere", "full_trust", "Pick the repo's top folder (the one with .git in it)."),
        ("top", "read_only_agent", "Linking a repo needs Secure or Full trust."),
        ("top", "chat_only", "Linking a repo needs Secure or Full trust."),
    ],
)
async def test_a_link_that_cant_be_named_or_shared_opens_no_dialog(
    rooms_page, room, repo, folder, mode, words
):
    room.answer("/admin/view", view(mode))
    status, got = await post(rooms_page, "repo-link", {"path": str(repo / folder)})
    assert (status, got["code"], got["error"]) == (409, "refused", words)
    assert rooms_page.confirm.dialogs == [] and writes(room) == []


@pytest.mark.parametrize(
    ("seen", "lines"),
    [(view(), FULL_LINES), (view(others="secure"), ALONE_LINES), (view("secure"), SECURE_LINES)],
    ids=["full trust", "others at secure", "secure"],
)
async def test_new_rules_say_the_same_and_show_every_rule(rooms_page, room, seen, lines):
    room.answer("/admin/view", seen)
    rooms_page.confirm.answers = [True]
    status, got = await post(rooms_page, "repo-rules", {"repo": REPO, "shared": True, **RULES})
    assert (status, got["ok"]) == (200, True), got
    assert room.bodies(RULES_PATH) == [{"room": ROOM, "repo": REPO, "shared": True, **RULES}]
    ((title, message),) = rooms_page.confirm.dialogs
    assert title == "Share this repo with these rules?"
    assert all(line in message for line in lines), message
    assert 'Folder: "C:\\code\\a"\nEvery branch\nFolders: "src"\n' in message
    assert 'Kept back: "my <U+0020>secrets/, Screenshot 3.04<U+202F>PM, .env*, *.pem"' in message
    assert "Every branch and folder, except" not in message
    assert FINGERPRINTS[SAM_KEY] not in message


@pytest.mark.parametrize(
    ("tail", "path", "change"),
    [
        ("repo-rules", REPOS, {"repos": [linked(folders=None)]}),
        ("repo-rules", REPOS, {"repos": []}),
        ("repo-rules", "/admin/view", view("secure")),
        ("repo-link", "/admin/view", view(joined=PRIYA_KEY)),  # one more Full trust member
    ],
)
async def test_what_changes_under_the_dialog_writes_nothing(
    rooms_page, room, repo, tail, path, change
):
    rooms_page.confirm.answers = [True]
    rooms_page.confirm.while_open = lambda: room.answer(path, change)
    body = {"path": str(repo / "top")}
    if tail == "repo-rules":
        body = {"repo": REPO, "shared": True, **RULES}
    status, got = await post(rooms_page, tail, body)
    assert (status, got["code"]) == (409, "changed_meanwhile"), got
    assert writes(room) == []


async def test_stop_sharing_reads_nothing_and_never_asks(rooms_page, rooms_daemon):
    rooms_daemon.answer(RULES_PATH, {"repo": linked(shared=False)})
    status, got = await post(rooms_page, "repo-rules", {"repo": REPO, "shared": False})
    assert (status, got["repo"]["shared"]) == (200, False)
    assert rooms_daemon.calls == [(RULES_PATH, {"room": ROOM, "repo": REPO, "shared": False})]
    assert rooms_page.confirm.dialogs == []
    rooms_daemon.drop(RULES_PATH)
    _, got = await post(rooms_page, "repo-rules", {"repo": REPO, "shared": False})
    assert got["error"].startswith("Couldn't tell whether it happened")


async def test_deny_writes_nothing(rooms_page, room, repo):
    rooms_page.confirm.answers = [False, False]
    _, got = await post(rooms_page, "repo-link", {"path": str(repo / "top")})
    assert got["denied"] is True
    _, got = await post(rooms_page, "repo-rules", {"repo": REPO, "shared": True, **RULES})
    assert got["denied"] is True
    assert writes(room) == []
