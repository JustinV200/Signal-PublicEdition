// The Members tab (spec 8): the people by role, pending joins, history and join codes.
import { useRef, useState } from "react";
import type { MembersPart } from "../../../../api/rooms";
import { look, PartGate, refreshRoom, useRoomPart } from "../../../../rooms";
import { Button, useIsHeld, useSteadyOrder } from "../../../../ui";
import type { RoomTabProps } from "../room/types";
import { RequestCard } from "../votes";
import { AlsoNotes, useAlsoNotes } from "./AlsoNotes";
import type { ReportAlso } from "./AlsoNotes";
import { CodesSection } from "./codes/CodesSection";
import { groupMembers } from "./groups";
import type { MemberGroup } from "./groups";
import { HistorySection } from "./history/HistorySection";
import { MemberRow } from "./row/MemberRow";
import type { Editor } from "./row/MemberRow";
import { useAskedFocus } from "./useAskedFocus";

type OpenEditor = { key: string; editor: Editor } | null;

interface GroupProps extends RoomTabProps {
  group: MemberGroup;
  isHeld: boolean;
  open: OpenEditor;
  setOpen(next: OpenEditor): void;
  onAlso: ReportAlso;
}

function Group({ group, isHeld, open, setOpen, ...props }: GroupProps) {
  // Rows keep their places while you use the list, so a click lands on whom you meant.
  const order = useSteadyOrder(
    group.members.map((member) => member.key),
    isHeld,
  );
  return (
    <section>
      <h3 className={`hud-label ${look.eyebrow}`}>{group.title}</h3>
      <ul className={look.rows}>
        {order.map((key) => {
          const member = group.members.find((row) => row.key === key);
          if (!member) return null;
          return (
            // TODO: `warnings` gets forked posts and Q12's flags once the daemon sends them.
            <MemberRow
              key={key}
              {...props}
              member={member}
              warnings={[]}
              editor={open?.key === key ? open.editor : null}
              onEditor={(editor) => setOpen(editor && { key, editor })}
            />
          );
        })}
      </ul>
    </section>
  );
}

/** PENDING: every join request. Unloaded is said so, never shown as none. */
export function Pending({ pending, ...props }: RoomTabProps & Pick<MembersPart, "pending">) {
  const ref = useRef<HTMLHeadingElement>(null);
  useAskedFocus(props.room.id, "pending", ref);
  if (pending?.length === 0) return null;
  return (
    <section className={look.section}>
      <h3 ref={ref} tabIndex={-1} className={`hud-label ${look.eyebrow}`}>
        PENDING
      </h3>
      {pending === null ? (
        <p className={look.line} role="status">
          Couldn&apos;t load the requests.
          <Button onClick={() => refreshRoom(props.room.id, ["members"])}>Check again</Button>
        </p>
      ) : (
        pending.map((request) => <RequestCard key={request.id} {...props} request={request} />)
      )}
    </section>
  );
}

export function MembersPanel(props: RoomTabProps) {
  const { room, now } = props;
  const part = useRoomPart(room.id, "members");
  const listRef = useRef<HTMLDivElement>(null);
  const isHeld = useIsHeld(listRef);
  const [open, setOpen] = useState<OpenEditor>(null);
  const also = useAlsoNotes(room.id);
  return (
    <div>
      <div ref={listRef}>
        <PartGate part={part} what="members" onRetry={() => refreshRoom(room.id, ["members"])}>
          {(data) => (
            <>
              {data.unchecked.includes("online") && (
                <p className={look.line} role="status">
                  Couldn&apos;t check who&apos;s online.
                </p>
              )}
              {groupMembers(data.members).map((group) => (
                <Group
                  key={group.title}
                  {...props}
                  group={group}
                  isHeld={isHeld}
                  open={open}
                  setOpen={setOpen}
                  onAlso={also.report}
                />
              ))}
              <Pending {...props} pending={data.pending} />
            </>
          )}
        </PartGate>
      </div>
      {/* Below the list, so a new line never moves a row under the pointer. */}
      <AlsoNotes notes={also.notes} dismiss={also.dismiss} />
      <HistorySection room={room.id} now={now} />
      <CodesSection {...props} />
    </div>
  );
}
