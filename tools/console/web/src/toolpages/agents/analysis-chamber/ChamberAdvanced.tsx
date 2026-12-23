// The analysis chamber's Advanced block (ds3 agents spec 3): where runs and private runs
// are kept (the settings rows' values, with Copy), whether the report kit is built (the
// check's words, and the build command when not), the daemon's log folder and the note
// that runs no longer show on Tasks. All text; paths are never links.
import { useMemo } from "react";
import { CopyButton } from "../../../ui";
import type { AdvancedData } from "../../frame";
import styles from "../agents.module.css";
import { parseChamberAdvanced } from "./parse";

/** The check's words when the kit isn't built. */
const KIT_NOT_BUILT = "kit not built";

/** A settings row's value as text; "" when the row is missing. */
function settingText(data: AdvancedData, id: string): string {
  const value = data.settings.find((row) => row.id === id)?.value;
  return typeof value === "string" ? value : "";
}

/** A fact whose value is a path with Copy. */
function PathRow({ label, path }: { label: string; path: string }) {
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

/** The block. */
export function ChamberAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseChamberAdvanced(data.extra), [data.extra]);
  const isKitMissing = data.status?.words.includes(KIT_NOT_BUILT) ?? false;
  return (
    <div className={styles.advanced}>
      <dl className={styles.facts}>
        <PathRow label="Runs folder" path={settingText(data, "analyses_root")} />
        <PathRow label="Private runs" path={settingText(data, "private_root")} />
        <dt>Kit</dt>
        <dd>
          {isKitMissing ? "not built" : "built"}
          {isKitMissing && data.status?.command && (
            <>
              <code>{data.status.command}</code>
              <CopyButton text={data.status.command} />
            </>
          )}
        </dd>
        <PathRow label="Daemon log folder" path={extra?.logDir ?? ""} />
      </dl>
      <p className={styles.quiet}>Runs used to be listed on Tasks; from M2 they show only here.</p>
    </div>
  );
}
