// `YOUR TOOLS IN THIS ROOM`: the picks and room full auto. A value that couldn't be read is
// never drawn, and whatever may be on keeps a button that turns it off.
import { setAccess } from "../../../../../api/rooms";
import type { RoomAccess, RoomsResult } from "../../../../../api/rooms";
import { look, refreshRoom } from "../../../../../rooms";
import { knownOf, mayBeOn, NotKnown, TakeBack } from "../form";
import type { SectionProps } from "../parts";
import { FullAuto } from "./FullAuto";
import { NO_TOOLS } from "./picks";
import { ToolPicks } from "./ToolPicks";

const EVERY_TOOL_WARNING =
  "These tools can be used by every ask and request that runs on this PC, whoever sent it. " +
  "Everyone in the room sees the results. One member can start up to 12 asks (if you run asks) " +
  "and 12 requests an hour here, on your Claude plan, and each can use a tool many times.";

/** `Use no tools here`, from the reply: full auto still allows every tool. */
function noToolsWords(result: RoomsResult): string {
  const { access } = result as RoomsResult & { access?: RoomAccess };
  return access?.fullAuto
    ? "Saved, but room full auto is on, so every tool can still be used."
    : NO_TOOLS;
}

export function ToolAccess({ room, settings, blockedWhy, isIdle }: SectionProps) {
  const known = knownOf(settings, "access");
  const reread = () => refreshRoom(room.id);
  const isBelow = room.yourMode !== "secure" && room.yourMode !== "full_trust";
  const access = known.kind === "known" && !isIdle && !isBelow ? known.value : null;
  return (
    <div className={look.field}>
      {!isIdle && <NotKnown known={known} what="what the agent may use" onRetry={reread} />}
      {!isIdle && isBelow && <p className={look.hint}>Opt in to Secure to choose tools here.</p>}
      {!isIdle && <p className={look.hint}>{EVERY_TOOL_WARNING}</p>}
      {access && (
        <>
          <FullAuto room={room.id} isOn={access.fullAuto} blockedWhy={blockedWhy} />
          <ToolPicks
            room={room.id}
            saved={access.toolPicks}
            isFullAuto={access.fullAuto}
            blockedWhy={blockedWhy}
          />
        </>
      )}
      {/* While the switch is on screen it does this job. */}
      <TakeBack
        label="Turn room full auto off"
        done="Room full auto is off."
        isOffered={!access && mayBeOn(known, (value) => !value.fullAuto)}
        run={() => setAccess(room.id, { fullAuto: false })}
        onSettled={reread}
      />
      <TakeBack
        // A new one when full auto goes on or off: `No tools` from before would be untrue.
        key={String(known.kind === "known" && known.value.fullAuto)}
        label="Use no tools here"
        done={noToolsWords}
        isOffered={mayBeOn(known, (value) => value.toolPicks.length === 0)}
        run={() => setAccess(room.id, { noTools: true })}
        onSettled={reread}
      />
    </div>
  );
}
