// The row a member's `Grants…`, `Powers…` or `Invite to room…` opens.
import { setGrants, setPowers } from "../../../../../api/rooms";
import type { Member, RoomsListing } from "../../../../../api/rooms";
import { GRANT_WORDS, keyedName, POWER_WORDS, refreshRoom } from "../../../../../rooms";
import type { ReportAlso } from "../AlsoNotes";
import { InviteToRoom } from "./InviteToRoom";
import type { Editor } from "./RowButtons";
import { TickForm } from "./TickForm";

interface RowEditorProps {
  editor: Editor;
  /** Why the button that opened this is off now; null when it isn't. */
  offReason: string | null;
  room: string;
  member: Member;
  listing: RoomsListing;
  onClose(): void;
  onAlso: ReportAlso;
}

export function RowEditor(props: RowEditorProps) {
  const { editor, offReason, room, member, listing, onClose, onAlso } = props;
  const name = keyedName(member);
  const saved = () => refreshRoom(room);
  const form = { offReason, onSaved: saved, onClose };
  if (editor === "grants")
    return (
      <TickForm
        {...form}
        legend={`Grants for ${name}`}
        words={GRANT_WORDS}
        current={member.grants}
        saveLabel="Save grants"
        save={(next) => setGrants(room, member.key, next)}
        onAlso={(also) => onAlso({ what: `Grants for ${name}`, also })}
      />
    );
  if (editor === "powers")
    return (
      <TickForm
        {...form}
        legend={`Powers for ${name}`}
        words={POWER_WORDS}
        current={member.powers}
        saveLabel="Save powers"
        save={(next) => setPowers(room, member.key, next)}
        onAlso={(also) => onAlso({ what: `Powers for ${name}`, also })}
      />
    );
  if (offReason) return null;
  return <InviteToRoom listing={listing} room={room} member={member} onClose={onClose} />;
}
