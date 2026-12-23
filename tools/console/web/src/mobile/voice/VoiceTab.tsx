// The phone page's Voice tab: the PC's voice hub as the desktop's Voice view
// shows it (state in words with its dot, Start voice / Stop voice, the
// heard / said feed; it already stacks below 720px), with the app's
// `Phone mic and glasses` row above it. A button's outcome shows on the
// shell's result strip.
import type { RefObject } from "react";
import { VoiceView } from "./VoiceView";
import { BridgeLink } from "./BridgeLink";

/** The Voice tab inside the shell's scrolling `<main>`. */
export function VoiceTab({ scrollRef }: { scrollRef: RefObject<HTMLElement | null> }) {
  return (
    <>
      <div className="frame">
        <BridgeLink />
      </div>
      <VoiceView scrollRef={scrollRef} />
    </>
  );
}
