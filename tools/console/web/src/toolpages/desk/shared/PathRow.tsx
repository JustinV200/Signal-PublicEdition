// A fact whose value is a path or a command to copy: label, the text in <code> and Copy, then
// optional words (a time, a count). Rendered inside a <dl className={styles.facts}>; never a
// link, never run.
import { CopyButton } from "../../../ui";

interface PathRowProps {
  label: string;
  /** The path or command, shown and copied as is. */
  path: string;
  /** After the Copy button: `newest backup 14:02`, `3 files`. */
  extra?: string;
}

/** The `dt` and `dd` pair. */
export function PathRow({ label, path, extra }: PathRowProps) {
  return (
    <>
      <dt>{label}</dt>
      <dd>
        <code>{path}</code>
        <CopyButton text={path} />
        {extra && <span>{extra}</span>}
      </dd>
    </>
  );
}
