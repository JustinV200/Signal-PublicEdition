// One member (spec 8): presence, key and name, role, what they may do, and your buttons.
import { useRef, useState } from "react";
import type { RefObject } from "react";
import type { Member } from "../../../../../api/rooms";
import {
  ActionLine,
  GRANT_WORDS,
  keyedName,
  lastSeenWords,
  look,
  MODE_NAMES,
  PersonLabel,
  POWER_WORDS,
  WarnText,
} from "../../../../../rooms";
import { ConfirmInPlace, Mark } from "../../../../../ui";
import type { RoomTabProps } from "../../room/types";
import type { ReportAlso } from "../AlsoNotes";
import { otherRooms } from "./InviteToRoom";
import { memberActions } from "./memberActions";
import type { ActionId } from "./memberActions";
import { isEditor, RowButtons } from "./RowButtons";
import type { Editor } from "./RowButtons";
import { RowEditor } from "./RowEditor";
import { useMemberWrites } from "./useMemberWrites";

export type { Editor } from "./RowButtons";

interface MemberRowProps extends RoomTabProps {
  member: Member;
  /** This row's open editor; only one in the whole list is. */
  editor: Editor | null;
  onEditor(next: Editor | null): void;
  /** Where a change's `also` lines go; the panel keeps them when this row moves or goes. */
  onAlso: ReportAlso;
  /** Short lines under the row, shown with `!`. */
  warnings?: string[];
}

function Presence({ member, now }: { member: Member; now: number }) {
  if (member.online === null) return <span>? couldn&apos;t check</span>;
  return (
    <span>
      <Mark shape={member.online ? "disc" : "ring"} /> {member.online ? "online" : "offline"}
      {!member.online && <span className={look.hint}> {lastSeenWords(member.lastSeen, now)}</span>}
    </span>
  );
}

function About({ member }: { member: Member }) {
  return (
    <div className={look.meta}>
      <PersonLabel person={member} />
      {member.grants.length > 0 && (
        <span>{member.grants.map((grant) => GRANT_WORDS[grant]).join(" · ")}</span>
      )}
      {member.role === "manager" && member.powers.length > 0 && (
        <span>powers: {member.powers.map((power) => POWER_WORDS[power]).join(", ")}</span>
      )}
      {member.optInText && (
        <span>
          <Mark shape="half" />{" "}
          {member.mode ? `still ${MODE_NAMES[member.mode]} (hasn't opted in)` : "hasn't opted in"}
        </span>
      )}
    </div>
  );
}

/** What the row's buttons do, its open editor and the question `Kick` asks first. */
function useRowState(props: MemberRowProps, rowRef: RefObject<HTMLLIElement | null>) {
  const { member, room, editor, onEditor, refreshList } = props;
  const writes = useMemberWrites(room.id, member.key, refreshList, (what, also) =>
    props.onAlso({ what: `${what} ${keyedName(member)}`, also }),
  );
  const [isKicking, setIsKicking] = useState(false);
  const pick = (id: ActionId) => {
    if (isEditor(id)) onEditor(editor === id ? null : id);
    else if (id === "kick") setIsKicking(true);
    else if (id === "message") void writes.message();
    else void writes.change(id);
  };
  const close = () => {
    // Back to the button that opened it, which stays while the editor is up.
    rowRef.current?.querySelector<HTMLElement>(`[data-action="${editor}"] button`)?.focus();
    onEditor(null);
  };
  const kick = async () => {
    await writes.change("kick");
    setIsKicking(false);
  };
  return { writes, isKicking, setIsKicking, pick, close, kick };
}

export function MemberRow(props: MemberRowProps) {
  const { member, room, editor, listing, warnings = [] } = props;
  const rowRef = useRef<HTMLLIElement>(null);
  const row = useRowState(props, rowRef);
  const actions = memberActions(member, room, {
    dmsBuilt: listing.dmsBuilt,
    hasOtherRoom: otherRooms(listing, room.id).length > 0,
    blockedWhy: props.blockedWhy,
    ownerBlockedWhy: props.ownerBlockedWhy,
  });
  const name = keyedName(member);
  const open = actions.find((action) => action.id === editor);
  return (
    <li ref={rowRef}>
      <Presence member={member} now={props.now} />
      <span>
        <span className={look.name} title={member.keyFull}>
          {name}
        </span>
        {member.you && " (you)"} {member.role ?? "? couldn't check role"}
        {member.mode === null && " ? couldn't check mode"}
      </span>
      {row.isKicking ? (
        <div className={look.flag}>
          <ConfirmInPlace
            question={`Kick ${name}? They keep their copy (it can't be wiped) but get nothing new.`}
            onYes={row.kick}
            onNo={() => row.setIsKicking(false)}
          />
        </div>
      ) : (
        <RowButtons
          actions={actions}
          editor={editor}
          isPending={row.writes.action.isPending}
          onPick={row.pick}
        />
      )}
      <About member={member} />
      <div className={look.flag}>
        {open && editor && (
          <RowEditor
            key={editor}
            editor={editor}
            offReason={open.offReason}
            room={room.id}
            member={member}
            listing={listing}
            onClose={row.close}
            onAlso={props.onAlso}
          />
        )}
        <ActionLine action={row.writes.action} usesDialog={row.writes.usesDialog} />
        {warnings.map((warning) => (
          <p key={warning}>
            <WarnText>{warning}</WarnText>
          </p>
        ))}
      </div>
    </li>
  );
}
