// A room's detail as the daemon answers it, for the store's and the hooks' tests.
import type { RoomDetail } from "../../../src/api/rooms";

export const DETAIL = {
  head: { id: "r", online: 0 },
  members: {
    ok: true,
    data: { members: [{ key: "k", online: false, lastSeen: null }], pending: [], kicked: [] },
  },
  files: { ok: true, data: { rows: [] } },
  agent: { ok: true, data: { asks: [{ ask: "read" }] } },
} as unknown as RoomDetail;
