// The Preview button under the Audio hub's voice field: it asks the running Voice hub to speak
// its sample line in the voice now in the field (saved or not, so a pick can be heard before
// it is saved). When Voice isn't running nothing plays and the words say why. The outcome is a
// check or cross mark and words, so it never rests on colour. It belongs to the voice it was
// asked for, so a new pick hides it.
import { useState } from "react";
import { isDict, postToolAction, UnauthorizedError } from "../../../../api";
import { useStore } from "../../../../state";
import { Button, Mark } from "../../../../ui";
import shared from "../../shared/hardware.module.css";

export const PREVIEW_PATH = "/api/tools/audiohub/preview";

interface Outcome {
  /** The voice the owner asked to hear. */
  voice: string;
  isOk: boolean;
  words: string;
}

/** The server's `{ok, words}` reply as an outcome. */
function outcomeOf(voice: string, reply: unknown): Outcome {
  if (isDict(reply) && typeof reply.ok === "boolean" && typeof reply.words === "string") {
    return { voice, isOk: reply.ok, words: reply.words };
  }
  return { voice, isOk: false, words: "failed: the console sent a reply it couldn't read" };
}

/** Preview and its outcome line, for the voice in `draft`. */
export function VoicePreview({ draft }: { draft: string }) {
  const { dispatch } = useStore();
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [isPending, setIsPending] = useState(false);
  const shown = outcome?.voice === draft ? outcome : null;

  const preview = async () => {
    setIsPending(true);
    try {
      setOutcome(outcomeOf(draft, await postToolAction(PREVIEW_PATH, { voice: draft })));
    } catch (failure) {
      if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      const words = failure instanceof Error ? failure.message : String(failure);
      setOutcome({ voice: draft, isOk: false, words: `failed: ${words}` });
    } finally {
      setIsPending(false);
    }
  };

  return (
    <div className={shared.outcome}>
      <Button
        onClick={() => void preview()}
        pending={isPending}
        quietReason={draft === "" ? "pick a voice first" : undefined}
      >
        Preview
      </Button>
      <span role="status" className={shown?.isOk === false ? shared.fail : shared.caption}>
        {shown && (
          <>
            <Mark shape={shown.isOk ? "check" : "cross"} /> {shown.words}
          </>
        )}
      </span>
    </div>
  );
}
