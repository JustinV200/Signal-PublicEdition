// Whether agents on this PC may put files in the room. `On` opens this PC's desktop dialog;
// `Ask` from `Off` asks here; taking back goes at once. The value is the daemon's, never a
// default of ours.
import { useId, useState } from "react";
import { setShareSetting } from "../../../../../api/rooms";
import { ActionLine, look, refreshRoom, useRoomAction } from "../../../../../rooms";
import { AskFirst, knownOf, mayBeOn, NotKnown, TakeBack } from "../form";
import type { SectionProps } from "../parts";

type Sharing = "off" | "ask" | "on";

const CHOICES: [Sharing, string][] = [
  ["off", "Off"],
  ["ask", "Ask me each time"],
  ["on", "On"],
];
export const HINT =
  "Whether agents on this PC may put files in this room's folder, where every member gets them.";
export const ASK_QUESTION = "Let agents here ask you to share files?";
export const OFF_WORDS = "Saved. Files already shared stay.";

interface RadiosProps {
  value: Sharing;
  isPending: boolean;
  /** Why nothing more can be given now; null when it can. */
  why: string | null;
  choose(next: Sharing): void;
}

function Radios({ value, isPending, why, choose }: RadiosProps) {
  const name = useId();
  const rank = (sharing: Sharing) => CHOICES.findIndex(([each]) => each === sharing);
  return (
    <fieldset className={look.choices}>
      <legend>Agents may share files</legend>
      {CHOICES.map(([sharing, label]) => (
        <label key={sharing} className={look.choice}>
          <input
            type="radio"
            name={name}
            checked={value === sharing}
            // Less is never greyed.
            disabled={isPending || (why !== null && rank(sharing) > rank(value))}
            onChange={() => choose(sharing)}
          />
          {label}
        </label>
      ))}
    </fieldset>
  );
}

export function AgentSharing({ room, settings, blockedWhy }: SectionProps) {
  const known = knownOf(settings, "fileSharing");
  const action = useRoomAction();
  const [isAsking, setIsAsking] = useState(false);
  const [wasOn, setWasOn] = useState(false);
  const reread = () => refreshRoom(room.id);
  const isFullTrust = room.mode === "full_trust";
  const value = known.kind === "known" && isFullTrust ? known.value : null;
  const why = blockedWhy ?? (room.yourMode === "full_trust" ? null : "Opt in to Full trust first");
  const save = async (sharing: Sharing) => {
    setWasOn(sharing === "on");
    const done = sharing === "off" ? OFF_WORDS : "Saved.";
    await action.run(() => setShareSetting(room.id, sharing), { lead: "Not changed", done });
    reread();
  };
  const choose = (next: Sharing) => {
    setIsAsking(next === "ask" && value === "off");
    if (!(next === "ask" && value === "off")) void save(next);
  };
  return (
    <div className={look.field}>
      {isFullTrust && <NotKnown known={known} what="the file sharing setting" onRetry={reread} />}
      {value && (
        <>
          <Radios value={value} isPending={action.isPending} why={why} choose={choose} />
          <p className={look.hint}>{HINT}</p>
          {why && value !== "on" && <p className={look.reason}>{why}</p>}
        </>
      )}
      {isAsking && value === "off" && (
        <AskFirst
          question={ASK_QUESTION}
          yes="Ask me each time"
          onNo={() => setIsAsking(false)}
          onYes={() => {
            setIsAsking(false);
            void save("ask");
          }}
        />
      )}
      <ActionLine action={action} usesDialog={wasOn} />
      <TakeBack
        label="Turn file sharing off"
        done={OFF_WORDS}
        // The radios do this job while they show.
        isOffered={!value && mayBeOn(known, (sharing) => sharing === "off")}
        run={() => setShareSetting(room.id, "off")}
        onSettled={reread}
      />
    </div>
  );
}
