// The composer's entry component: with no props it is Home's, sending to the
// shown agent with that agent's skills and commands; a room passes its own.
import { ComposerBox } from "./ComposerBox";
import { useHomeCommands } from "./home/useHomeCommands";
import { useHomeTarget } from "./home/useHomeTarget";
import type { CommandSource, ComposerTarget } from "./seam";

interface ComposerProps {
  target?: ComposerTarget;
  commands?: CommandSource;
}

/** The composer; `target` says where Send goes and `commands` what the lists show. */
export function Composer({ target, commands }: ComposerProps = {}) {
  // Both Home hooks always run (rules of hooks); neither fetches until a list opens.
  const homeTarget = useHomeTarget();
  const homeCommands = useHomeCommands();
  return (
    <ComposerBox
      target={target ?? homeTarget}
      source={commands ?? homeCommands}
      isHome={target === undefined}
    />
  );
}
