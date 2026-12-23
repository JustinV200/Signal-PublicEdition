// The one line above the box says what Send would do with the draft: never that the room gets
// what will run on your Main, or what won't be sent at all.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { CommandRow } from "../../../../../src/api";
import type { RoomHead, RoomsListing } from "../../../../../src/api/rooms";
import { boxFor } from "../../../../../src/shell/home/composer";
import { StoreProvider } from "../../../../../src/state";
import RoomComposer from "../../../../../src/toolpages/comms/rooms/composer";

const reads = vi.hoisted(() => ({ rows: [] as object[] }));
const roomSkill = vi.hoisted(() => (name: string) => ({
  name,
  description: "",
  state: "approved",
  problem: null,
}));
vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  useRoomPart: () => ({
    data: {
      enabled: true,
      available: true,
      skills: [roomSkill("report"), roomSkill("both")],
      unchecked: [],
    },
    error: null,
  }),
}));
vi.mock("../../../../../src/shell/home/composer/send/useCommandList", () => ({
  useCommandList: () => ({ rows: reads.rows, status: "ready", error: null, reload: () => {} }),
}));
vi.mock("../../../../../src/state", async (original) => ({
  ...(await original<object>()),
  // Home's own target is made too, though the room's replaces it.
  useStore: () => ({
    dispatch: () => {},
    state: { agents: { tree: { main: { id: "m" }, managers: [] }, target: null } },
  }),
}));

const mine = (name: string) =>
  ({ name, kind: "skill", source: "user", path: `C:/s/${name}`, unique: true, supported: true,
    reason: "", description: "" }) as CommandRow; // prettier-ignore
reads.rows = [mine("deploy"), mine("both")];

const room = {
  id: "r1",
  name: "Website project",
  kind: "room",
  mode: "full_trust",
  yourMode: "full_trust",
  you: { canAct: {} },
} as RoomHead;

/** The text of the line the box is described by. */
function lineFor(draft: string, picked: CommandRow | null): string {
  const key = `r1:chat:${draft}:${picked ? "picked" : "typed"}`;
  boxFor(key).set({ draft, picked: picked && { row: picked, line: null } });
  const html = renderToStaticMarkup(
    <StoreProvider loginKey={null}>
      <RoomComposer
        room={room}
        thread="chat"
        draftKey={key}
        blockedWhy={null}
        ownerBlockedWhy={null}
        listing={{ rooms: [], dms: [] } as unknown as RoomsListing}
        unread={null}
        refreshList={() => {}}
        now={0}
      />
    </StoreProvider>,
  );
  const id = /<textarea[^>]*aria-describedby="([^" ]+)/.exec(html)![1];
  const inside = html.split(`<div id="${id}"`)[1].split("</div>")[0];
  // Nothing else on screen says who sees it.
  expect(html.match(/everyone|private to you/gi)?.length ?? 0).toBeLessThanOrEqual(1);
  return inside.slice(inside.indexOf(">") + 1).replace(/<[^>]*>/g, "");
}

const YOURS = "Runs on your Main · private to you unless you share the result";
const ROOMS = "Runs on the room agent · everyone here sees what you send and the answer";
const WONT = "This won&#x27;t send.";
const TO_ROOM = "To everyone in Website project";

describe("the line above a room's box", () => {
  it.each<[string, string, CommandRow | null, string]>([
    ["only yours, typed", "/deploy now", null, YOURS],
    ["only yours, picked", "/deploy now", mine("deploy"), YOURS],
    ["a room skill, typed", "/report", null, ROOMS],
    ["a shared name", "/both", null, "Two skills have this name. Send asks which."],
    ["unknown", "/nosuch", null, WONT],
    ["a command that goes nowhere", "/model", null, WONT],
    ["a command", "/compact", null, "Shorten what the room agent sees. Nothing is deleted."],
    ["slash text sent as a message", "/etc/hosts is wrong", null, TO_ROOM],
  ])("%s", (_, draft, picked, words) => {
    expect(lineFor(draft, picked)).toBe(words);
  });
});
