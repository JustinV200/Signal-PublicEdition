// The names that mean you in an @mention, as the daemon's chat/mentions.py `own_labels` works
// them out. Part of rooms/chat.
import type { Member } from "../../api/rooms";

/**
 * Your name without spaces, its first word, your first key group, and the first two joined by
 * `-`. The groups come from the full key: the short one can be the whole key.
 */
export function yourLabels(member: Pick<Member, "name" | "keyFull"> | undefined): string[] {
  if (!member) return [];
  const [first, second] = member.keyFull.split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  const words = (member.name ?? "").split(/\s+/).filter(Boolean);
  const labels = [words.join(""), words[0], first, second && `${first}-${second}`];
  return [...new Set(labels.filter((label): label is string => Boolean(label)))];
}
