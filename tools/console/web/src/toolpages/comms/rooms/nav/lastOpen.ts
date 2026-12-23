// Tells the server which room to open next time. Compared with the last id this window sent:
// the list's `lastRoom` is as old as the list, so it only speaks before the first send.

let sent: string | null = null;

export function sendLastOpen(
  room: string,
  listed: string | null,
  send: (room: string) => Promise<unknown>,
): void {
  if (room === (sent ?? listed)) return;
  sent = room;
  // Only a convenience: a failure changes nothing on screen, and the next opening tries again.
  send(room).catch(() => {
    if (sent === room) sent = null;
  });
}
