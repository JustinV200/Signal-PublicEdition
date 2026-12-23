// The contract between the room composer and its two sources: commands/ and skills/.
import type { CommandRow } from "../../../../api";
import type { CommandChoice, ComposerMessage, MenuGroup } from "../../../../shell/home/composer";

export type RowMessage = Extract<ComposerMessage, { kind: "command" }> & { row: CommandRow };
/** `note` shows above the box after a send; "" for none. */
export type Ran = { kind: "sent"; note: string } | { kind: "kept"; words: string | null };

export interface RoomSource {
  status: "loading" | "error" | "ready";
  error: string | null;
  reload(): void;
  groups(list: "skills" | "slash", query: string): MenuGroup[];
  /** What a typed name could mean, greyed rows included; null when that can't be told yet. */
  find(name: string): CommandChoice[] | null;
  /** The line above the box for a row it would run now; null when Send would send nothing. */
  line(message: RowMessage): string | null;
  /** Runs one of its own rows. Throws only for a definite refusal or a 401. */
  run(message: RowMessage): Promise<Ran>;
}
