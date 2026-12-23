// What the member relay's status line says. Pure.
import type { MemberRelay } from "../../../../../api/rooms";
import type { MarkShape } from "../../../../../ui";

/** The daemon counts the month's cap in decimal gigabytes. */
const GB = 1e9;

const inGb = (bytes: number) => (bytes / GB).toFixed(1).replace(/\.0$/, "");

/** The status of a relay that is on; null while it is off. */
export function relayStatus(relay: MemberRelay): { shape: MarkShape; words: string } | null {
  if (!relay.on) return null;
  // The daemon's error is also how a used-up month arrives, so it claims no more than that.
  if (relay.error) return { shape: "cross", words: `not relaying: ${relay.error}` };
  if (relay.usage?.spent) return { shape: "half", words: "at its cap: new links use other relays" };
  if (!relay.running) return { shape: "half", words: "starting" };
  // `reached` turns true only once another member connects (member_relay/host.py), so false
  // doesn't mean the port is closed.
  if (!relay.reached) {
    const words = "on, but nobody has connected through it yet. If that stays, check the port.";
    return { shape: "half", words };
  }
  const links = `relaying ${relay.clients} ${relay.clients === 1 ? "link" : "links"}`;
  if (!relay.usage) return { shape: "disc", words: links };
  const used = `${inGb(relay.usage.usedBytes)} of ${inGb(relay.usage.monthlyBytes)} GB this month`;
  return { shape: "disc", words: `${links} · ${used}` };
}
