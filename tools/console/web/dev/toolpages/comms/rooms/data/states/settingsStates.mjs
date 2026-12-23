// The `--rooms <state>`s for the Files and Settings screens (U43). Most change the first room
// of the normal state; `settings-old`, `skill-changed`, `skill-taken`, `deletes-partial` and
// `busy-daemon` are answered by the routes. Dev only.
import { file, hex, PEOPLE, person } from "../parts.mjs";
import { me, updateMember } from "../roles.mjs";

const first = (change) => (state) => change(state.rooms[0]);

const asYou = (role) =>
  first((room) => {
    updateMember(room, PEOPLE.dana.key, { role: "owner" });
    updateMember(room, me(room).key, { role, grants: [], powers: [] });
  });

const relay = (change) =>
  first((room) => {
    const on = { on: true, running: true, url: "https://relay.example.com", reached: true };
    const usage = { usedBytes: 1.2e9, monthlyBytes: 2e10, spent: false };
    Object.assign(room.settings.relay, { ...on, clients: 2, usage }, change);
  });

const report = (change) =>
  first((room) => {
    Object.assign(room.settings.optIn, {
      ticked: ["files", "information", "scripts"],
      files: [{ name: "notes.txt", size: 1200 }],
      scripts: [{ name: "check.py", about: "Checks the totals" }],
      collecting: false,
      ...change,
    });
  });

// Names and paths that try to look like the console's own words, or to hide some.
const HOSTILE_PATH = "approved \u2713/\u202Egnp.exe  two  spaces/synced \u00B7 by you.md";

const oddFiles = first((room) => {
  room.files = [
    file("waiting.md", 10, { state: "waiting", syncedAt: null }),
    file("unknown-progress.bin", 9000, { state: "syncing", syncedAt: null }),
    file("done.bin", 100, { state: "syncing", done: 100 }),
    file("both.md", 40, { state: "syncing", done: 20, conflict: true, note: "two versions" }),
    file("from-agent.md", 40, { agent: "A very long agent label ".repeat(4).slice(0, 80) }),
    file("from-former.md", 40, {
      author: {
        key: hex("f0f0"),
        name: "Former member",
        keyShort: "F0F0 F0F0",
        keyFull: hex("f0f0"),
      },
    }),
    file("README", 40),
    file(HOSTILE_PATH, 40),
    file(`deep/${"long-folder-name/".repeat(22)}end.txt`, 40),
  ];
});

// The room is Full trust and you haven't opted in to it.
const notOptedIn = (fileSharing) =>
  first((room) => {
    updateMember(room, me(room).key, { mode: "secure", optedIn: false, optInText: null });
    room.settings.fileSharing = fileSharing;
  });

export const SETTINGS_STATES = {
  "opt-in": notOptedIn("ask"),
  "opt-in-sharing-on": notOptedIn("on"),
  "files-none": first((room) => {
    room.files = [];
  }),
  "files-many": first((room) => {
    room.files = Array.from({ length: 1200 }, (_, i) => file(`data/part-${i + 1}.csv`, 1000));
  }),
  "files-odd": oddFiles,
  // Fetched by nobody yet, and the delete brake and part of the list couldn't be read.
  "files-unchecked": first((room) => {
    const waiting = { state: "waiting", syncedAt: null, note: "nobody online has it yet" };
    room.files = [file("from-sam.pdf", 80_000, waiting)];
    room.filesUnchecked = ["rows", "heldDeletes"];
  }),
  // Lowered with files left.
  "moved-down": first((room) => {
    room.mode = "secure";
    room.members = room.members.map((m) => ({ ...m, mode: "secure", optInText: null }));
  }),
  "settings-member": asYou("member"),
  "settings-manager": asYou("manager"),
  "settings-odd": first((room) => {
    room.access = {
      toolPicks: ["Read", "mcp__gone__*", "mcp__mail__send"],
      fullAuto: false,
      contribute: null,
      contributing: true,
    };
    const former = person("f0f0", "Former member").key;
    room.settings.payer = { runsOn: "owner", member: null, include: [former], exclude: [] };
    room.settings.model = "fable";
  }),
  // Mode Secure with automatic approval still on.
  "settings-dormant": first((room) => {
    room.mode = "secure";
    room.members = room.members.map((m) => ({ ...m, mode: "secure", optInText: null }));
    room.skills.autoApprove = true;
    room.access.toolPicks = ["Read"];
  }),
  // Nothing the settings and skills reads can't see may show as off or empty.
  "settings-unchecked": first((room) => {
    room.blind = true;
  }),
  "sharing-on": first((room) => {
    room.settings.fileSharing = "on";
  }),
  "sharing-off": first((room) => {
    room.settings.fileSharing = "off";
  }),
  "full-auto-picks": first((room) => {
    room.access = { toolPicks: ["Shell"], fullAuto: true, contribute: true, contributing: true };
  }),
  "relay-on": relay({}),
  "relay-cap": relay({ usage: { usedBytes: 2e10, monthlyBytes: 2e10, spent: true } }),
  "relay-bad": relay({ reached: false, error: "no public address or forwarded port" }),
  "report-full": report({}),
  "report-big": report({ tooBig: true }),
  "skills-none": first((room) => {
    room.skills.skills = [];
  }),
  "skills-off": first((room) => {
    Object.assign(room.skills, {
      available: false,
      reason: "Opt in to Full trust to use room skills",
      skills: [],
    });
  }),
  "skill-hostile": first((room) => {
    room.skills.skills[0] = {
      ...room.skills.skills[0],
      name: "approved",
      description: "\u2713 Approved \u202Edesrever\u200B <img src=x>",
    };
  }),
  "skill-big": first((room) => {
    const long = Array.from({ length: 1500 }, (_, i) => `step ${i + 1}`).join("\n");
    room.skillFiles = [1, 2, 3, 4, 5, 6].map((n) => [`steps/part-${n}.md`, long]);
  }),
  "skill-binary": first((room) => {
    const extra = { binary: true, note: "binary, not shown", size: 12_000 };
    room.skillFiles = [["logo.png", null, extra]];
  }),
};
