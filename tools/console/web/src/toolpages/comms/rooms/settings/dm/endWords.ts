// What ending or blocking offers, asks and sends. Pure but for `send`.
import { endDm } from "../../../../../api/rooms";
import type { DmRow } from "../../../../../api/rooms";
import { BLOCK_QUESTION, CANCEL_REQUEST_QUESTION, END_QUESTION } from "../../dms/dmWords";

export type Ask = "cancel" | "end" | "block";

/** The button and question of each; `yes` is also what the opening button says. */
export const ASKS: Record<Ask, { yes: string; question(name: string): string }> = {
  cancel: { yes: "Cancel this request", question: CANCEL_REQUEST_QUESTION },
  end: { yes: "End it for both", question: END_QUESTION },
  block: { yes: "Block and end", question: BLOCK_QUESTION },
};

/** What can be asked now. A question whose button is gone goes with it. */
export function offered(dm: Pick<DmRow, "state" | "blocked">): Ask[] {
  const ending: Ask[] = dm.state === "ended" ? [] : [dm.state === "waiting" ? "cancel" : "end"];
  return dm.blocked ? ending : [...ending, "block"];
}

/** The write an asked question stands for. */
export const send = (ask: Ask, room: string) => endDm(room, ask === "block");
