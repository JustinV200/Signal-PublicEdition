// After `Close` on a room that left this PC: what shows, through fixed and random moves.
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { RoomsListing } from "../../../../src/api/rooms";
import {
  closePlace,
  closeRoomForGood,
  currentPlace,
  noteShown,
  openPlace,
  openRoom,
  openTab,
  placeFor,
  useNav,
} from "../../../../src/toolpages/comms/rooms/nav";
import { pickRow } from "../../../../src/toolpages/comms/rooms/paneFocus";
import { listing, room } from "./listing";

const lastRoomNow = () => {
  const Probe = () => String(useNav().lastRoom);
  const last = renderToStaticMarkup(createElement(Probe));
  return last === "null" ? null : last;
};

/** What shows, at both widths. */
const showing = (list: RoomsListing) =>
  [false, true].map((isStacked) => placeFor(currentPlace(), lastRoomNow(), list, isStacked));

describe("after a room is closed for good", () => {
  const isRoomAt = (list: RoomsListing) => showing(list).some((place) => place?.kind === "room");

  it("opens again like any room once rejoined", () => {
    openRoom("back");
    noteShown("back");
    closeRoomForGood("back");
    noteShown(null);
    openRoom("back");
    expect(showing(listing(["back"]))).toEqual([room("back"), room("back")]);
  });

  it("opens nothing on New room then Cancel", () => {
    openRoom("a");
    noteShown("a");
    closeRoomForGood("a");
    openPlace({ kind: "create" });
    closePlace();
    expect(isRoomAt(listing(["b"]))).toBe(false);
  });

  it("gives Back the joining row of the room just left", () => {
    closeRoomForGood("a");
    openPlace({ kind: "joining", room: "a", name: "A" });
    closePlace();
    expect(pickRow(["other", "a"], ["a", lastRoomNow()])).toBe("a");
  });

  it("keeps Cancel on the room you were in, though it vanished behind New room", () => {
    openRoom("a");
    noteShown("a");
    openPlace({ kind: "create" });
    noteShown(null);
    closePlace();
    expect(showing(listing(["b"]))[0]).toEqual(room("a"));
  });

  it.each(Array.from({ length: 40 }, (_, index) => index + 1))(
    "keeps the rules through random moves (seed %i)",
    (first) => {
      let seed = first;
      const next = (size: number) => (seed = (seed * 48271) % 2147483647) % size;
      const ids = ["a", "b", "c"];
      const inTruth = new Set(ids);
      const joining = new Set<string>();
      // The list lags the truth until a step says it caught up.
      let listed = [...ids];
      let chosen: string | null = null;
      let isClosed = false;
      const view = () => placeFor(currentPlace(), lastRoomNow(), listing(listed), false);
      const settle = () => {
        const place = view();
        noteShown(place?.kind === "room" ? place.room : null);
      };
      const open = (id: string, go: () => void) => {
        go();
        chosen = id;
        isClosed = false;
      };
      openRoom("a");
      chosen = "a";
      settle();
      const log: string[] = [];
      for (let step = 0; step < 60; step += 1) {
        const id = ids[next(ids.length)];
        const move = next(11);
        log.push(`${move}${id}`);
        const at = view();
        if (move === 0 && listed.includes(id)) open(id, () => openRoom(id));
        if (move === 1 && at?.kind === "room") openTab(at.room, "members");
        if (move === 2) openPlace({ kind: "create" });
        if (move === 3) closePlace();
        if (move === 4) inTruth.delete(id);
        if (move === 5 && at?.kind === "room" && !inTruth.has(at.room)) {
          closeRoomForGood(at.room);
          isClosed = true;
        }
        if (move === 6 && !inTruth.has(id)) joining.add(id);
        if (move === 7 && joining.has(id)) {
          openPlace({ kind: "joining", room: id, name: id });
          isClosed = false;
        }
        if (move === 8) {
          inTruth.add(id);
          joining.delete(id);
        }
        // Another tab and back: the panes unmount.
        if (move === 9) noteShown(null);
        if (move === 10) listed = [...inTruth];
        settle();

        const why = `seed ${first}: ${log.join(" ")}`;
        const [wide, stacked] = showing(listing(listed));
        // 1: after Close, no room until the owner opens one.
        if (isClosed) expect([wide?.kind, stacked?.kind], why).not.toContain("room");
        // 2: what the owner just opened is shown.
        if (move === 0 && listed.includes(id)) expect(wide, why).toEqual(room(id));
        // A room never shows that the owner didn't open.
        if (wide?.kind === "room") expect(wide.room, why).toBe(chosen);
      }
      noteShown(null);
    },
  );
});
