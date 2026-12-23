// Which sections Settings has, and that a question before giving something can't be answered
// at once.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { RoomSkillsPart, SettingsPart } from "../../../../../src/api/rooms";
import type { PartView } from "../../../../../src/rooms";
import { AskFirst } from "../../../../../src/toolpages/comms/rooms/settings/form";
import { shownSections } from "../../../../../src/toolpages/comms/rooms/settings/sections";

const off = { toolPicks: [], fullAuto: false, contribute: false, contributing: false };
const read = <T,>(data: object): PartView<T> => ({ data: data as T, error: null });
const failed: PartView<never> = {
  data: null,
  error: { error: "no", fix: "", command: "", code: "" },
};
const settings = (access: object = off) =>
  read<SettingsPart>({ access: { ...off, ...access }, unchecked: [] });
const skills = (autoApprove = false) =>
  read<RoomSkillsPart>({ autoApprove, skills: [], unchecked: [] });

const ALWAYS = "mode share relay relays room";

describe("shownSections", () => {
  it.each<[string, string, string, PartView<SettingsPart>, PartView<RoomSkillsPart>, string]>([
    ["Full trust", "room", "full_trust", settings(), skills(), "mode agent tools skills"],
    ["Chat only, all off", "room", "chat_only", settings(), skills(), "mode"],
    [
      "Chat only with things still on",
      "room",
      "chat_only",
      settings({ fullAuto: true, contribute: true }),
      skills(true),
      "mode agent* tools* skills*",
    ],
    [
      "Secure with automatic approval on",
      "room",
      "secure",
      settings(),
      skills(true),
      "mode agent tools skills*",
    ],
    ["Chat only, reads failed", "room", "chat_only", failed, failed, "mode agent* tools* skills*"],
  ])("%s", (_name, kind, mode, settingsView, skillsView, first) => {
    const room = { kind, mode, standing: { state: "normal" } } as never;
    const shown = shownSections(room, settingsView, skillsView).map(
      ({ id, isIdle }) => id + (isIdle ? "*" : ""),
    );
    const [mode_, ...middle] = first.split(" ");
    expect(shown.join(" ")).toBe([mode_, ...middle, ...ALWAYS.split(" ").slice(1)].join(" "));
  });

  it.each([
    ["removed", "room", "room"],
    ["left", "dm", "room"],
    ["unknown", "dm", "dm"],
  ])("a room you're %s from (%s) has only %s", (state, kind, id) => {
    const room = { kind, mode: "full_trust", standing: { state } } as never;
    expect(shownSections(room, failed, failed).map((section) => section.id)).toEqual([id]);
  });
});

describe("AskFirst", () => {
  it("opens with yes off, and Cancel first", () => {
    const html = renderToStaticMarkup(
      <AskFirst question="Turn it on?" yes="Turn on" onYes={() => {}} onNo={() => {}} />,
    );
    expect(html.indexOf("Cancel")).toBeLessThan(html.indexOf("Turn on</button>"));
    expect(html).toMatch(/aria-disabled="true"[^>]*>Turn on<\/button>/);
  });
});
