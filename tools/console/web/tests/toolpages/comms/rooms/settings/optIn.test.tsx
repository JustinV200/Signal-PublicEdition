// Opting in sends the hash of the summary on screen and your own trust tick; a summary that
// changed meanwhile is dropped, never agreed to.
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Review } from "../../../../../src/toolpages/comms/rooms/optin/Review";

const page = vi.hoisted(() => ({
  sharing: "ask" as string | null,
  seen: { current: null as string | null },
  confirm: (() => {}) as () => void,
  optIn: vi.fn(),
  drop: vi.fn(),
  done: vi.fn(),
}));

// Effects run at once and the ref is kept, as over the draws of a mounted component.
vi.mock("react", async (original) => ({
  ...(await original<object>()),
  useEffect: (effect: () => void) => effect(),
  useRef: () => page.seen,
}));
vi.mock("../../../../../src/api/rooms", async (original) => ({
  ...(await original<object>()),
  optIn: page.optIn,
}));
vi.mock("../../../../../src/rooms", async (original) => ({
  ...(await original<object>()),
  refreshRoom: () => {},
  useRoomPart: () =>
    page.sharing
      ? { data: { fileSharing: page.sharing, unchecked: [] }, error: null }
      : { data: null, error: { code: "", error: "no" } },
  useRoomAction: () => ({
    clear: () => {},
    run: async (call: () => Promise<{ kind: string }>) => {
      const result = await call();
      return result.kind === "done" ? result : null;
    },
  }),
}));
vi.mock("../../../../../src/toolpages/comms/rooms/join/summary", () => ({
  useSummary: () => ({
    state: { shown: { summary: { hash: "h1", mode: "secure" } }, form: { isTrusted: true } },
    error: null,
    drop: page.drop,
  }),
  SummaryView: (props: { onConfirm(): void }) => {
    page.confirm = props.onConfirm;
    return null;
  },
}));

async function confirm(reply: object) {
  page.optIn.mockResolvedValue(reply);
  renderToStaticMarkup(
    <Review room="r" noteDone={() => page.done} onCancel={() => {}} refreshList={() => {}} />,
  );
  page.confirm();
  await new Promise((settle) => setTimeout(settle, 0));
}

beforeEach(() => vi.clearAllMocks());

describe("opting in", () => {
  it("sends what was shown", async () => {
    await confirm({ kind: "done" });
    expect(page.optIn).toHaveBeenCalledWith("r", "h1", true);
    expect(page.done).toHaveBeenCalled();
    expect(page.drop).not.toHaveBeenCalled();
  });

  it("keeps the summary and your tick over a failed reread, not over a change", () => {
    page.seen.current = null;
    for (const sharing of ["ask", null, "ask", null, "on"]) {
      page.sharing = sharing;
      expect(page.drop).not.toHaveBeenCalled();
      renderToStaticMarkup(
        <Review room="r" noteDone={() => page.done} onCancel={() => {}} refreshList={() => {}} />,
      );
    }
    expect(page.drop).toHaveBeenCalledTimes(1);
    page.sharing = "ask";
  });

  it("drops a summary that changed meanwhile", async () => {
    await confirm({ kind: "refused", code: "changed_meanwhile" });
    expect(page.drop).toHaveBeenCalled();
    expect(page.done).not.toHaveBeenCalled();
  });
});
