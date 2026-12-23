// What a setting is known to be: an unread one is never off, on or empty.
import { describe, expect, it } from "vitest";
import type { SettingsPart } from "../../../../../src/api/rooms";
import type { PartView } from "../../../../../src/rooms";
import { knownOf, mayBeOn } from "../../../../../src/toolpages/comms/rooms/settings/form";

const error = (code: string) => ({ error: "no", fix: "", command: "", code });
const access = { toolPicks: [], fullAuto: false, contribute: null, contributing: null };
const part = (over: object) => ({ access, unchecked: [], ...over }) as unknown as SettingsPart;

describe("knownOf", () => {
  it.each<[string, PartView<SettingsPart>, string, boolean]>([
    ["nothing read yet", { data: null, error: null }, "reading", true],
    ["a good read saying off", { data: part({}), error: null }, "known", false],
    ["old data after a failed read", { data: part({}), error: error("") as never }, "failed", true],
    ["named unchecked", { data: part({ unchecked: ["access"] }), error: null }, "failed", true],
    ["null and not named", { data: part({ access: null }), error: null }, "notBuilt", false],
    ["no route yet", { data: null, error: error("not_built") as never }, "notBuilt", false],
  ])("%s", (_name, view, kind, isOffered) => {
    const known = knownOf(view, "access");
    expect(known.kind).toBe(kind);
    expect(mayBeOn(known, (value) => !value.fullAuto)).toBe(isOffered);
  });
});
