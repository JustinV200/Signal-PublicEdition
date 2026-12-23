// Reading the waiting recovery code. A reply with no key means only this page can keep the code,
// so it is held here before anyone else sees the reply, even if the pane has closed.
import { readRecoveryCode } from "../../../../api/rooms";
import type { RoomsResult } from "../../../../api/rooms";
import { holdRecoveryCode } from "./held";

type CodeReply = RoomsResult<{ recoveryCode: string | null; recoveryKey: string | null }>;

const inFlight = new Map<string, Promise<CodeReply>>();

/** One request per room at a time: a second caller gets the one already out. */
export function readCode(room: string, name: string): Promise<CodeReply> {
  const out = inFlight.get(room);
  if (out) return out;
  const request = readRecoveryCode(room)
    .then((reply) => {
      if (reply.kind === "done") {
        const code = reply.recoveryCode ?? "";
        holdRecoveryCode({ room, name, code, key: reply.recoveryKey });
      }
      return reply;
    })
    .finally(() => inFlight.delete(room));
  inFlight.set(room, request);
  return request;
}
