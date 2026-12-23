// JOIN CODES (spec 8): make one, see the open ones, revoke.
import { useEffect, useRef } from "react";
import type { JoinCode } from "../../../../../api/rooms";
import { look, PartGate, refreshRoom, useRoomPart } from "../../../../../rooms";
import type { RoomTabProps } from "../../room/types";
import { useAskedFocus } from "../useAskedFocus";
import { CodeRow } from "./CodeRow";
import { timeLeft } from "./codeWords";
import { MakeCode } from "./MakeCode";
import { newCodes } from "./newCode";
import { NewCodePanel } from "./NewCodePanel";

const HOLDERS_ONLY = "Owner, managers or members who can invite";

/** After a revoke or Done, focus goes to the next code's Revoke, else to `Make a code`. */
function useFocusAfter(codes: readonly JoinCode[], made: boolean) {
  const ref = useRef<HTMLElement>(null);
  const wanted = useRef<{ gone: string; next: string } | null>(null);
  useEffect(() => {
    const want = wanted.current;
    if (!want || made || codes.some((code) => code.id === want.gone)) return;
    wanted.current = null;
    const row = ref.current?.querySelector(`[data-code="${CSS.escape(want.next)}"] button`);
    const make = ref.current?.querySelector("[data-make] button");
    ((row ?? make) as HTMLElement | null | undefined)?.focus();
  });
  return {
    ref,
    after(gone: string, next: string) {
      wanted.current = { gone, next };
    },
  };
}

export function CodesSection({ room, now, blockedWhy }: RoomTabProps) {
  const part = useRoomPart(room.id, "codes");
  const made = newCodes.use(room.id);
  const codes = part.data?.codes ?? [];
  const { ref: sectionRef, after } = useFocusAfter(codes, made !== null);
  const makeRef = useRef<HTMLDivElement>(null);
  useAskedFocus(room.id, "make-code", makeRef);
  const { canAct, role } = room.you;
  const notHolder = role === null ? "Couldn't check your role" : HOLDERS_ONLY;
  const offReason = blockedWhy ?? (canAct.invite ? null : notHolder);
  return (
    <section ref={sectionRef} className={look.section}>
      <h3 className={`hud-label ${look.eyebrow}`}>JOIN CODES</h3>
      {made ? (
        <NewCodePanel
          made={made}
          onDone={() => {
            after("", "");
            newCodes.clear(room.id);
          }}
        />
      ) : (
        <div ref={makeRef} data-make="">
          <MakeCode room={room.id} offReason={offReason} />
        </div>
      )}
      <PartGate part={part} what="codes" onRetry={() => refreshRoom(room.id, ["codes"])}>
        {({ codes: rows }) => {
          const live = rows.flatMap((code) => {
            const left = timeLeft(code.expiresAt, now);
            return left === null ? [] : [{ code, left }];
          });
          if (live.length === 0) return <p className={look.hint}>No active codes.</p>;
          return (
            <ul className={look.rows}>
              {live.map(({ code, left }, index) => (
                <CodeRow
                  key={code.id}
                  room={room.id}
                  code={code}
                  youKey={room.you.key}
                  left={left}
                  revoke={canAct.invite ? { offReason: blockedWhy } : null}
                  onRevoked={() => after(code.id, live[index + 1]?.code.id ?? "")}
                />
              ))}
            </ul>
          );
        }}
      </PartGate>
    </section>
  );
}
