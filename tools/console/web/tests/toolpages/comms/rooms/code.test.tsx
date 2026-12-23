// The Code tab: an unknown state claims nothing, Stop sends only the stop, a failed link keeps
// what was typed, and the rules boxes read back as the lists they send.
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { LinkedRepo, RoomHead } from "../../../../src/api/rooms";
import { LinkRepo, paths } from "../../../../src/toolpages/comms/rooms/code/LinkRepo";
import { RepoRow } from "../../../../src/toolpages/comms/rooms/code/RepoRow";
import {
  RulesForm,
  rulesBody,
  rulesText,
} from "../../../../src/toolpages/comms/rooms/code/RulesForm";

const page = vi.hoisted(() => ({
  presses: new Map<string, (() => void) | null>(),
  posted: vi.fn(),
  isPending: false,
  discard: vi.fn(),
}));

// An edit held equal to the rules, as after a save whose answer was lost.
vi.mock("../../../../src/toolpages/comms/rooms/settings/form", async (original) => ({
  ...(await original<object>()),
  SaveRow: () => null,
  useDraft: () => ({ isTouched: false, value: undefined, discard: page.discard }),
}));

vi.mock("../../../../src/ui", async (original) => ({
  ...(await original<object>()),
  Button: (props: { children: unknown; offReason?: string; onClick(): void }) => {
    page.presses.set(String(props.children), props.offReason ? null : props.onClick);
    return <button>{String(props.children)}</button>;
  },
}));
vi.mock("../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  refreshRoom: () => {},
  ActionLine: () => null,
  useRoomAction: () => ({
    isPending: page.isPending,
    run: async (call: () => Promise<{ kind: string }>) => {
      const result = await call();
      return result.kind === "done" ? result : null;
    },
  }),
}));
vi.mock("../../../../src/api/rooms/request", async (original) => ({
  ...(await original<object>()),
  postRoom: page.posted,
}));

const repo = (over: Partial<LinkedRepo> = {}): LinkedRepo => ({
  id: "r1",
  name: "website",
  path: "C:\\code\\website",
  remote: "github.com/a/website",
  alsoLinkedBy: null,
  shared: true,
  rules: { branches: null, folders: ["src"], exclude: ["data/"], builtinExclude: [".env"] },
  ...over,
});
const room = { id: "room", mode: "full_trust", yourMode: "full_trust" } as RoomHead;

function row(shown: LinkedRepo): string {
  page.presses.clear();
  return renderToStaticMarkup(<RepoRow room="room" repo={shown} blockedWhy="no link" />);
}

const settle = () => new Promise((done) => setTimeout(done, 0));

beforeEach(() => {
  vi.clearAllMocks();
  paths.clear(room.id);
});

describe("code tab", () => {
  it("claims nothing when sharing is unknown, and still offers Stop", async () => {
    const html = row(repo({ shared: null }));
    expect(html).toContain("Couldn&#x27;t check whether this is shared.");
    expect(html).not.toContain("Shared<");
    expect([...page.presses.keys()]).toEqual(["Stop sharing", "Unlink"]);
    page.posted.mockResolvedValue({ kind: "done" });
    page.presses.get("Stop sharing")!();
    await settle();
    expect(page.posted.mock.calls[0]!.slice(0, 3)).toEqual([
      "room",
      "repo-rules",
      { repo: "r1", shared: false },
    ]);
    // While a press is out, the row's other answers say why they wait.
    page.isPending = true;
    expect(row(repo())).toContain("waiting for the last answer");
    expect(page.presses.get("Stop sharing")).toBeNull();
    expect(page.presses.get("Unlink")).toBeNull();
    page.isPending = false;
  });

  it("lets Close drop an edit that already is the rules", () => {
    page.presses.clear();
    const close = vi.fn();
    renderToStaticMarkup(<RulesForm room="room" repo={repo()} blockedWhy={null} onClose={close} />);
    page.presses.get("Close")!();
    expect(page.discard).toHaveBeenCalled();
    expect(close).toHaveBeenCalled();
  });

  it("keeps the typed path through a failed link and clears it on a good one", async () => {
    const link = async (kind: string) => {
      page.presses.clear();
      renderToStaticMarkup(<LinkRepo room={room} blockedWhy={null} />);
      page.posted.mockResolvedValue({ kind });
      page.presses.get("Link…")!();
      await settle();
    };
    paths.set(room.id, "C:\\code\\website ");
    await link("refused");
    expect(paths.get(room.id)).toBe("C:\\code\\website ");
    await link("done");
    expect(paths.get(room.id)).toBeNull();
  });

  it("sends each box's lines, blank meaning all", () => {
    expect(rulesBody(repo(), rulesText(repo()))).toEqual({
      repo: "r1",
      branches: null,
      folders: ["src"],
      exclude: ["data/"],
    });
    const typed = { branches: " main \n\n dev\n", folders: " \n", exclude: "" };
    expect(rulesBody(repo(), typed)).toEqual({
      repo: "r1",
      branches: ["main", "dev"],
      folders: null,
      exclude: [],
    });
    // Sharing none stays none until something is typed.
    const none = repo({ rules: { ...repo().rules, branches: [], folders: [] } });
    expect(rulesBody(none, rulesText(none))).toMatchObject({ branches: [], folders: [] });
    expect(rulesBody(none, typed)).toMatchObject({ branches: ["main", "dev"], folders: [] });
    expect(row(none)).toContain("Folders: <bdi>none</bdi>");
  });
});
