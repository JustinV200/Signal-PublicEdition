// The Audio hub's words (ds6 spec 1): the tab's and the state row's. Pure.
import type { VoiceState } from "../../../api";
import type { MarkShape } from "../../../ui";
import { startedByWords } from "../../../status";
import type { EventsData } from "../../frame";

/** The state row's pieces: a mark, the word, the detail after it and whether it is a warning. */
export interface VoiceStateWords {
  mark: MarkShape;
  word: string;
  detail: string;
  isWarn: boolean;
}

/** The tab's words: the phase while running (`running` when none is known), `stopped`; "" before the first state. */
export function voiceTabWords({ app }: EventsData): string {
  const voice = app.server?.voice;
  if (!voice) return "";
  if (!voice.running) return "stopped";
  return voice.phase && voice.phase !== "off" ? voice.phase : "running";
}

/** `● Running · listening · started by the console`, `◐ Running · starting`, `○ Stopped`. */
export function voiceStateWords(voice: VoiceState | undefined): VoiceStateWords {
  if (!voice?.running) return { mark: "ring", word: "Stopped", detail: "", isWarn: false };
  const phase = voice.phase && voice.phase !== "off" ? voice.phase : "";
  const isStarting = phase === "starting";
  const detail = [phase, startedByWords(voice.startedBy)].filter(Boolean).join(" · ");
  return { mark: isStarting ? "half" : "disc", word: "Running", detail, isWarn: isStarting };
}
