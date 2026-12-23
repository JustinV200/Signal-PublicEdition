// The side column's Relays and Privacy settings: this PC's, for every room. A failed read
// draws no switch.
import type { ComponentType } from "react";
import { setRoomsSettings } from "../../../../../api/rooms";
import { useRoomsSettings } from "../../shared";
import { knownPart, NotKnown, TakeBack } from "../form";
import { Privacy } from "./Privacy";
import { Relays } from "./Relays";

/** A failed read hides the switches, never the way to turn them off. */
const TURN_OFFS = [
  { field: "sendTyping", label: "Stop showing when I'm typing", done: "Typing is now off." },
  { field: "sendReceipts", label: "Stop sending read receipts", done: "Receipts are now off." },
] as const;

const SideSettings: ComponentType = () => {
  const view = useRoomsSettings();
  const known = knownPart(view);
  return (
    <>
      <NotKnown known={known} what="the settings for this PC" onRetry={view.retry} />
      <Relays view={view} reread={view.retry} />
      {TURN_OFFS.map(({ field, label, done }) => (
        <TakeBack
          key={field}
          label={label}
          done={done}
          isOffered={known.kind === "failed"}
          run={() => setRoomsSettings({ [field]: false })}
          onSettled={view.retry}
        />
      ))}
      {known.kind === "known" && (
        <Privacy
          sendTyping={known.value.sendTyping}
          sendReceipts={known.value.sendReceipts}
          reread={view.retry}
        />
      )}
    </>
  );
};

export default SideSettings;
