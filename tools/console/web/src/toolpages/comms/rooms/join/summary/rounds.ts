// The reading half of the late-reply rule: a reply is used only if its round is still the
// current one and no read started later has already landed. Older reads aren't cancelled.

export interface Ticket {
  round: number;
  sent: number;
}

export function createRounds() {
  let round = 0;
  let sent = 0;
  let landed = 0;
  return {
    /** Call as a read is sent. */
    start: (): Ticket => ({ round, sent: ++sent }),
    /** Call with its reply or error; false: ignore it. */
    take(ticket: Ticket): boolean {
      if (ticket.round !== round || ticket.sent < landed) return false;
      landed = ticket.sent;
      return true;
    },
    /** Everything already sent is out of date. */
    next: (): void => void (round += 1),
  };
}
