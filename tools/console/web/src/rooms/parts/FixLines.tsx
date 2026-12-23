// A failure's way forward: the fix in words, and the command to copy.
import { CopyButton } from "../../ui";

/** Each of the two shows only when the server gave it. */
export function FixLines({ fix, command }: { fix: string; command: string }) {
  return (
    <>
      {fix && <span>Fix: {fix}</span>}
      {command && (
        <>
          <code>{command}</code>
          <CopyButton text={command} />
        </>
      )}
    </>
  );
}
