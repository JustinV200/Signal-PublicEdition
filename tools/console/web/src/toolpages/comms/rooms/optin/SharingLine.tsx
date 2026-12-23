// What agents may do with files once you're in Full trust, said before you agree to it.
import { setShareSetting } from "../../../../api/rooms";
import type { SettingsPart } from "../../../../api/rooms";
import { look, refreshRoom, WarnText } from "../../../../rooms";
import { TakeBack } from "../settings/form";
import type { Known } from "../settings/form";
import { sharingLine } from "./optInWords";

export interface SharingLineProps {
  room: string;
  known: Known<NonNullable<SettingsPart["fileSharing"]>>;
}

export function SharingLine({ room, known }: SharingLineProps) {
  const line = known.kind === "reading" ? null : sharingLine(known);
  return (
    <>
      {line && (
        <p className={look.line} role="status">
          {line.isWarning ? <WarnText>{line.words}</WarnText> : line.words}
        </p>
      )}
      <TakeBack
        label="Turn file sharing off"
        done="File sharing is off."
        isOffered={known.kind === "failed"}
        run={() => setShareSetting(room, "off")}
        onSettled={() => refreshRoom(room)}
      />
    </>
  );
}
