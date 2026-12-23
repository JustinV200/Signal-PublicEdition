// Who you are in a mock room. Your member row is the one source: the head, the list row,
// `canAct` and the below-mode standing are all worked out from it (contract 4.6). Dev only.

/** Least to most trusted. */
export const MODE_RANK = ["chat_only", "read_only_agent", "secure", "full_trust"];

export const me = (room) => room.members.find((member) => member.you);

export const updateMember = (room, key, change) => {
  room.members = room.members.map((m) => (m.key === key ? { ...m, ...change } : m));
};

// Standings in which nothing can be written (Amendment 11).
const GONE = ["removed", "left", "ended"];

export function canAct(room) {
  const { role, grants, powers } = me(room);
  const isOwner = role === "owner";
  const isManager = isOwner || role === "manager";
  const can = {
    invite: isOwner || grants.includes("invite") || (isManager && powers.includes("invite")),
    kickMembers: isManager,
    kickManagers: isOwner,
    promoteDemote: isOwner,
    grants: isManager,
    powers: isOwner,
    settings: isManager || grants.includes("settings"),
    mode: isOwner,
    end: isOwner,
    transfer: isOwner,
    clear: isOwner || (isManager && powers.includes("clear")),
  };
  if (!GONE.includes(room.standing.state)) return can;
  return Object.fromEntries(Object.keys(can).map((name) => [name, false]));
}

export function standing(room) {
  const yourMode = me(room).mode;
  if (room.standing.state !== "normal" || yourMode === room.mode) return room.standing;
  return { state: "below_mode", yourMode };
}
