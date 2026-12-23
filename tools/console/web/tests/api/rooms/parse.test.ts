// The rooms parsers: the contract's examples survive, bad rows are dropped, and an unknown
// value never reads as more permissive than it is.
import { describe, expect, it } from "vitest";
import {
  parseListing,
  parsePreview,
  parseRoomDetail,
  parseRoomsAdvanced,
  parseRoomSkillReview,
  parseSummaryRead,
  parseThreadPage,
} from "../../../src/api/rooms";
import { detail, hex, listing, sam, thread } from "./examples";

const ALLOWS = {
  sharedFolder: true,
  roomSkills: false,
  roomAgent: true,
  requestsToYourMain: false,
  codeWipSharing: true,
  intents: false,
};

describe("rooms parsers", () => {
  it("reads the contract's examples unchanged", () => {
    expect(parseListing(listing)).toEqual(listing);
    expect(parseRoomDetail(detail, ["members"])).toEqual(detail);
    expect(parseThreadPage(thread)).toEqual(thread);
  });

  it("drops rows without an id and fails a part it wasn't sent", () => {
    const list = parseListing({ rooms: [{ name: "x" }, null, listing.rooms[0]], dms: "no" });
    expect(list.rooms.map((room) => room.id)).toEqual([hex("7f3a")]);
    expect(list).toMatchObject({ dms: [], lastRoom: null });
    expect(parseRoomDetail({ head: detail.head }, ["files"]).files).toMatchObject({ ok: false });
    expect(() => parseRoomDetail({ head: {} }, [])).toThrow();
  });

  it.each([
    ["mode", { mode: "god" }],
    ["allows flag", { allows: { ...ALLOWS, intents: "no" } }],
    ["allows block", { allows: undefined }],
    ["hash, missing", { hash: undefined }],
    ["hash, a number", { hash: 7 }],
  ])("refuses a summary with an unreadable %s", (_name, wrong) => {
    const summary = { room: "a", hash: "b", mode: "secure", allows: ALLOWS };
    expect(parseSummaryRead({ ready: true, summary })).toMatchObject({ ready: true });
    const read = () => parseSummaryRead({ ready: true, summary: { ...summary, ...wrong } });
    expect(read).toThrow("couldn't read the room's summary");
  });

  it("reads a summary with an empty hash as one that can't be used", () => {
    const summary = { room: "a", hash: "", mode: "secure", allows: ALLOWS };
    expect(parseSummaryRead({ ready: true, summary })).toMatchObject({ summary: { hash: "" } });
  });

  it.each([
    ["AAAA-BBBB", "AAAA-BBBB"],
    [undefined, null],
    [7, null],
  ])("reads a preview's fingerprint %s as %s", (sent, read) => {
    expect(parsePreview({ fingerprint: sent }).fingerprint).toBe(read);
  });

  it("keeps every row of an incomplete skill review", () => {
    const rows = [{ path: "", note: "can't be shown", binary: false, text: "x" }, {}];
    const review = parseRoomSkillReview({ name: "a", digest: "", fileCount: 2, files: rows });
    expect(review.digest).toBe("");
    expect(review.files.map((file) => [file.path, file.note, file.text])).toEqual([
      ["", "can't be shown", "x"],
      ["", null, null],
    ]);
  });

  it.each([
    ["sent as null", null],
    ["missing", undefined],
    ["odd", "no"],
    ["negative", -1],
    ["a fraction", 1.5],
    ["a list of junk", [{}]],
  ])("keeps what couldn't be checked (%s) as null, never none or off", (_name, value) => {
    const fields = { fullAuto: value, toVote: value, sharesWaiting: value, unchecked: [] };
    const unchecked = { fullAuto: null, sharesWaiting: null };
    const row = parseListing({ rooms: [{ id: "a", ...fields }] }).rooms[0];
    expect(row).toMatchObject({ ...unchecked, toVote: null });
    expect(parseListing({ toVote: value }).toVote).toBeNull();
    const parts = parseRoomDetail(
      {
        head: { id: "a", ...fields, requests: value },
        members: { ok: true, data: { pending: value, unchecked: [] } },
      },
      ["members"],
    );
    expect(parts.head).toMatchObject({ ...unchecked, requests: null });
    expect(parts.members).toMatchObject({ data: { pending: null } });
  });

  it.each([
    ["missing", undefined],
    ["not a list", "work"],
    ["an unknown name", ["wallet"]],
  ])("reads an `unchecked` that is %s as nothing checked", (_name, value) => {
    const reply = { ok: true, data: { unchecked: value } };
    const raw = { head: { id: "a" }, files: reply, code: reply };
    expect(parseRoomDetail(raw, ["files", "code"])).toMatchObject({
      files: { data: { unchecked: ["rows", "folder", "heldDeletes"] } },
      code: { data: { unchecked: ["work", "warnings", "sharedFiles"] } },
    });
    expect(parseRoomsAdvanced({ unchecked: value }).unchecked).toEqual(["links", "roomsFolder"]);
  });

  it("lets a field named in `unchecked` claim nothing", () => {
    const said = { standing: { state: "normal" }, fullAuto: false, sharesWaiting: 0 };
    const unchecked = ["standing", "fullAuto", "sharesWaiting"];
    const blanked = { standing: { state: "unknown" }, fullAuto: null, sharesWaiting: null };
    const list = parseListing({
      rooms: [{ id: "a", ...said, toVote: 0, unchecked: [...unchecked, "toVote"] }],
      joining: [{ room: "b", stage: "joined", unchecked: ["stage"] }],
      toVote: 0,
      unchecked: ["toVote", "invites"],
    });
    expect(list.rooms[0]).toMatchObject({ ...blanked, toVote: null });
    expect(list.joining[0].stage).toBeNull();
    expect(list).toMatchObject({ toVote: null, unchecked: ["toVote", "invites"] });
    const head = { id: "a", ...said, requests: [], unchecked: [...unchecked, "requests"] };
    expect(parseRoomDetail({ head }, []).head).toMatchObject({ ...blanked, requests: null });
  });

  it.each([
    ["removed", "removed"],
    ["ended", "ended"],
    ["napping", "unknown"],
    [undefined, null],
  ])("reads a joining row's stage %s as %s", (stage, read) => {
    const list = parseListing({ joining: [{ room: "b", stage, unchecked: [] }] });
    expect(list.joining[0].stage).toBe(read);
  });

  // Missing is not known, never good news.
  it.each([
    [{ openHere: false, failed: 1, shared: false, leftOut: 3 }, [false, 1, false, 3]],
    [{}, [null, null, null, null]],
  ])("reads %j from the codes, repos and history", (sent, read) => {
    const author = { key: "k" };
    const raw = {
      head: { id: "a" },
      codes: { ok: true, data: { codes: [{ id: "c", author, ...sent }] } },
      code: { ok: true, data: { repos: [{ id: "r", ...sent }] } },
      history: { ok: true, data: { rows: [], ...sent } },
    };
    const { codes, code, history } = parseRoomDetail(raw, ["codes", "code", "history"]);
    expect([
      codes?.ok && codes.data.codes[0].openHere,
      codes?.ok && codes.data.codes[0].failed,
      code?.ok && code.data.repos[0].shared,
      history?.ok && history.data.leftOut,
    ]).toEqual(read);
  });

  it("keeps a checked none or off", () => {
    const none = { fullAuto: false, toVote: 0, sharesWaiting: 0 };
    expect(parseListing({ rooms: [{ id: "a", ...none, unchecked: [] }] }).rooms[0]).toMatchObject(
      none,
    );
    expect(parseListing({ toVote: 0, unchecked: [] }).toVote).toBe(0);
    const sent = { id: "a", requests: [], unchecked: [] };
    const head = parseRoomDetail({ head: sent }, []).head;
    expect(head.requests).toEqual([]);
  });

  // Null would mean main, so an author the daemon can't name must stay someone.
  it("keeps an unknown warning author", () => {
    const who = { key: "unknown", name: "someone", keyShort: "", keyFull: "" };
    const data = { warnings: [{ repo: "r", who }] };
    const part = parseRoomDetail({ head: { id: "a" }, code: { ok: true, data } }, ["code"]).code;
    expect(part?.ok && part.data.warnings[0].who).toEqual(who);
  });

  const room = (extra: object) => parseListing({ rooms: [{ id: "a", ...extra }] }).rooms[0];
  const head = (extra: object) => parseRoomDetail({ head: { id: "a", ...extra } }, []).head;
  const file = (row: object) => {
    const raw = { head: { id: "a" }, files: { ok: true, data: { rows: [row] } } };
    const part = parseRoomDetail(raw, ["files"]).files;
    return part?.ok ? part.data.rows[0] : null;
  };

  it.each([
    ["mode", () => room({ mode: "god" }).mode, "chat_only"],
    ["standing", () => room({ standing: { state: "great" } }).standing.state, "unknown"],
    ["role", () => head({ you: { role: "admin" } }).you.role, null],
    [
      "a member's mode (never `Chat only`)",
      () => {
        const data = { members: [{ key: "k", mode: "god" }] };
        const raw = { head: { id: "a" }, members: { ok: true, data } };
        const part = parseRoomDetail(raw, ["members"]).members;
        return part?.ok ? part.data.members[0].mode : "no part";
      },
      null,
    ],
    ["canAct", () => head({ you: { canAct: { end: "yes" } } }).you.canAct.end, false],
    ["file state", () => file({ path: "a", state: "done" })?.state, "waiting"],
    ["executable", () => file({ path: "a" })?.executable, true],
    [
      "message kind",
      () => parseThreadPage({ messages: [{ hash: "a", kind: "html" }] }).messages[0].kind,
      "unknown",
    ],
    [
      "answer without its answers (never `didn't answer`)",
      () => {
        const row = { hash: "a", kind: "answer", question: "q" };
        return parseThreadPage({ messages: [row] }).messages[0].kind;
      },
      "unknown",
    ],
    [
      "short key of a member sent without one",
      () => {
        const asker = { key: "k", name: "n" };
        return parseThreadPage({ messages: [{ hash: "a", asker }] }).messages[0].asker?.keyShort;
      },
      "",
    ],
    [
      "ask state (as `working`, per the contract)",
      () => {
        const who = { key: "k", name: "" };
        const row = { ask: "a", asker: who, runner: who, state: "napping" };
        const raw = { head: { id: "a" }, agent: { ok: true, data: { asks: [row] } } };
        const part = parseRoomDetail(raw, ["agent"]).agent;
        return part?.ok ? part.data.asks[0].state : null;
      },
      "working",
    ],
    [
      "share reason",
      () => {
        const data = { shares: [{ id: "s", why: "because" }] };
        const part = parseRoomDetail({ head: { id: "a" }, shares: { ok: true, data } }, [
          "shares",
        ]).shares;
        return part?.ok ? part.data.shares[0].why : null;
      },
      "unknown",
    ],
    ["preview allowed", () => parsePreview({ allowed: "sure" }).allowed, false],
    ["summary ready", () => parseSummaryRead({ ready: "yes", summary: sam }).ready, false],
  ])("reads an unknown %s as the least-permissive value", (_name, read, expected) => {
    expect(read()).toBe(expected);
  });
});
