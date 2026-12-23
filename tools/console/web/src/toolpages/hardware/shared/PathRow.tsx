// A path fact for an Advanced block's `<dl>`: label, the path in code, and Copy. Renders
// nothing for an empty path. Shared by the hardware pages' Advanced blocks.
import { CopyButton } from "../../../ui";

/** A `dt`/`dd` pair for one path. */
export function PathRow({ label, path }: { label: string; path: string }) {
  if (!path) return null;
  return (
    <>
      <dt>{label}</dt>
      <dd>
        <code>{path}</code>
        <CopyButton text={path} />
      </dd>
    </>
  );
}
