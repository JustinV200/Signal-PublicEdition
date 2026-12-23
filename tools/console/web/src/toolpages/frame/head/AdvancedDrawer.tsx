// The Advanced drawer (ds3 frame spec 3.3): everything that isn't essential. The
// tool's facts (id, platform, MCP server, hooks, scheduled task, state folder, log,
// setup), its buttons, the advanced-level settings under `More settings`, and the
// page's own `Advanced` slot under a rule. It opens with a rise and closes at once.
import type { ComponentType } from "react";
import type { PageSettingRow, StatusData } from "../../../api";
import { useStore } from "../../../state";
import { Button, CopyButton } from "../../../ui";
import { autostartWords, setupWords } from "../data/factWords";
import { SettingsForm } from "../side/SettingsForm";
import type { AdvancedData } from "../types";
import styles from "./head.module.css";

interface AdvancedDrawerProps {
  tool: string;
  status: StatusData | null;
  /** Every settings row; the drawer shows the advanced-level ones. */
  settings: readonly PageSettingRow[];
  /** The page's own slot and its data; none when the page has no Advanced. */
  Slot?: ComponentType<{ data: AdvancedData }>;
  /** The slot's sub-head, e.g. `Usage details`. */
  slotTitle: string;
  slotData: AdvancedData;
  isChecking: boolean;
  onCheckAgain: () => void;
  onSaved: () => Promise<void>;
}

/** `mail · added to Claude Code`, `not added`, or `none`. */
function mcpWords(status: StatusData | null): string {
  if (!status) return "…";
  if (status.mcp.length === 0) return "none";
  return `${status.mcp.join(", ")} · ${status.row?.wired ? "added to Claude Code" : "not added"}`;
}

/** `2: SubagentStart, SubagentStop`, or `none`. */
function hooksWords(status: StatusData | null): string {
  if (!status) return "…";
  return status.hooks.length === 0 ? "none" : `${status.hooks.length}: ${status.hooks.join(", ")}`;
}

/** The drawer. */
export function AdvancedDrawer({
  tool,
  status,
  settings,
  Slot,
  slotTitle,
  slotData,
  isChecking,
  onCheckAgain,
  onSaved,
}: AdvancedDrawerProps) {
  const { dispatch } = useStore();
  const advancedRows = settings.filter((row) => row.level === "advanced");
  return (
    <section className={`panel anim-rise ${styles.drawer}`} aria-labelledby="frame-advanced-h">
      <h2 id="frame-advanced-h" className={`hud-label ${styles.drawerHead}`}>
        Advanced
      </h2>
      <dl className={styles.facts}>
        <dt>Tool id</dt>
        <dd>{tool}</dd>
        <dt>Platform</dt>
        <dd>{status?.row?.platform || "…"}</dd>
        <dt>MCP server</dt>
        <dd>{mcpWords(status)}</dd>
        <dt>Hooks</dt>
        <dd>{hooksWords(status)}</dd>
        <dt>Runs at logon</dt>
        <dd>{autostartWords(status)}</dd>
        {status?.stateFolder && (
          <>
            <dt>State folder</dt>
            <dd>
              <code>{status.stateFolder}</code>
              <CopyButton text={status.stateFolder} />
            </dd>
          </>
        )}
        {status?.log && (
          <>
            <dt>Log</dt>
            <dd>
              <code>{status.log}</code>
              <CopyButton text={status.log} />
            </dd>
          </>
        )}
        <dt>Setup</dt>
        <dd>{setupWords(status?.row ?? null)}</dd>
      </dl>
      <div className={styles.drawerButtons}>
        <Button onClick={onCheckAgain} pending={isChecking}>
          Check again
        </Button>
        <Button onClick={() => dispatch({ type: "openSetup", tool })}>Run setup again</Button>
        <Button onClick={() => dispatch({ type: "view", view: "system" })}>
          Open Settings &gt; Tools
        </Button>
      </div>
      {advancedRows.length > 0 && (
        <div className={styles.drawerBlock}>
          <h3 className={styles.subhead}>More settings</h3>
          <SettingsForm tool={tool} rows={advancedRows} onSaved={onSaved} />
        </div>
      )}
      {Slot && (
        <div className={styles.drawerSlot}>
          <h3 className={styles.subhead}>{slotTitle}</h3>
          <Slot data={slotData} />
        </div>
      )}
    </section>
  );
}
