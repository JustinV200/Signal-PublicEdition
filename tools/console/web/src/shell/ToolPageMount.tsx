// A tool tab's content (ds1 3.6): the shell mounts the tool's page
// (toolpages' `pageFor`) in the frame (toolpages/frame) and passes only the
// route, the tool id and its D5 state; everything below the tab row is the
// frame's. A tool with no page yet (none exist until u06) gets one sentence
// saying so.
import { useStore } from "../state";
import { pageFor } from "../toolpages";
import type { ToolPageState } from "../toolpages";
import { ToolPageFrame } from "../toolpages/frame";
import styles from "./shell.module.css";

// Before the switch rows are read, a page opens as set up and on; its own read corrects it.
const UNKNOWN_STATE: ToolPageState = { setUp: true, active: true, showTab: true };

/** The open tool's page in the frame, or why there is none. */
export function ToolPageMount() {
  const { state } = useStore();
  const tool = state.toolPage ?? "";
  const page = pageFor(tool);
  const row = state.toolSwitches?.find((r) => r.id === tool);
  if (!page) {
    return (
      <p className={`frame ${styles.noPage}`} role="status">
        {row?.name ?? tool} has no page yet.
      </p>
    );
  }
  const pageState = row
    ? { setUp: row.setUp, active: row.active, showTab: row.showTab }
    : UNKNOWN_STATE;
  return <ToolPageFrame page={page} route={`tool/${tool}`} tool={tool} state={pageState} />;
}
