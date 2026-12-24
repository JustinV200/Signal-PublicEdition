// The Fleet page's parse and words: a good, a partial and a junk view, and each state's words.
import { expect, it } from "vitest";
import {
  daysAgoWords,
  fleetTabWords,
  lastSeenWords,
  pairedWords,
  summaryWords,
  systemWords,
} from "../../../../src/toolpages/hardware/fleet/fleetWords";
import { parseFleetView } from "../../../../src/toolpages/hardware/fleet/parse";

const GOOD = {
  devices: [
    { name: "desk-pc", os: "windows", online: true, last_seen: null, this_pc: true, phone: false },
    { name: "laptop", os: "macOS", online: false, last_seen: "2026-12-18T10:00:00Z", phone: false },
    { name: "pixel", os: "android", online: true, last_seen: null, this_pc: false, phone: true },
  ],
  phone_access: {
    on: true,
    phones: [{ label: "Pixel", paired_at: 1_766_000_000, last_used_at: 1_766_400_000 }],
  },
};

it("parses a good view and words its summary and tab", () => {
  const view = parseFleetView(GOOD);
  expect(view?.devices.map((d) => [d.name, d.isThisPc, d.isPhone, d.isOnline])).toEqual([
    ["desk-pc", true, false, true],
    ["laptop", false, false, false],
    ["pixel", false, true, true],
  ]);
  expect(view?.phoneAccess).toMatchObject({ kind: "on", phones: [{ label: "Pixel" }] });
  expect(summaryWords(view?.devices ?? [])).toBe("2 of 3 online");
  expect(fleetTabWords(view)).toBe("2 online");
});

it.each([
  [{ devices: [{ os: "linux" }, { name: " " }, 5, { name: "ok", last_seen: "junk" }] }, "ok"],
  [{ devices: [{ name: "ok" }], phone_access: { error: "can't read" } }, "ok"],
  [{ devices: [{ name: "ok" }], phone_access: "junk" }, "ok"],
])("keeps what it can of a partial view: %#", (raw, name) => {
  const view = parseFleetView(raw);
  expect(view?.devices.map((d) => d.name)).toEqual([name]);
  expect(view?.devices[0]?.lastSeen).toBeNull();
  expect(view?.phoneAccess.kind).toBe("error");
});

it.each([null, "x", 3, {}, { devices: "no" }])("reads junk %j as no view", (raw) => {
  expect(parseFleetView(raw)).toBeNull();
  expect(fleetTabWords(parseFleetView(raw))).toBe("");
});

it("reads phone access off as off", () => {
  expect(
    parseFleetView({ devices: [], phone_access: { on: false, phones: [] } })?.phoneAccess,
  ).toEqual({
    kind: "off",
  });
});

it.each([
  ["windows", "Windows"],
  ["linux", "Linux"],
  ["macOS", "macOS"],
  ["android", "Android"],
  ["iOS", "iPhone or iPad"],
  ["freebsd", "freebsd"],
  ["", "unknown system"],
])("says the system %j as %s", (system, words) => {
  expect(systemWords(system)).toBe(words);
});

it("words last seen and the paired days", () => {
  expect(lastSeenWords("2026-12-18T12:00:00", new Date(2026, 11, 23).getTime())).toBe(
    "last seen 18 Dec",
  );
  expect(lastSeenWords(null)).toBe("last seen not known");
  const later = new Date(2027, 0, 5).getTime();
  expect(lastSeenWords("2026-12-18T12:00:00", later)).toBe("last seen 18 Dec 2026");
  const now = new Date(2026, 11, 23, 15, 0).getTime();
  const at = (day: number) => new Date(2026, 11, day, 23, 59).getTime() / 1000;
  expect(daysAgoWords(at(23), now)).toBe("today");
  expect(daysAgoWords(at(22), now)).toBe("yesterday");
  expect(daysAgoWords(at(20), now)).toBe("3 days ago");
  expect(pairedWords({ label: "p", pairedAt: at(20), lastUsedAt: at(23) }, now)).toBe(
    "paired 3 days ago · last used today",
  );
});
