// Settings > Tools' list container (ds1 5.1): reads setup status and the switches, finds
// the hidden tabs' badges, and gives ToolsListView what it shows under the section header
// (counts and Check again), the intro line and the add result.
import { useMemo } from "react";
import { useStore } from "../../../state";
import { checkedAgo, useTicker } from "../../../time";
import { hasPage, pageFor } from "../../../toolpages";
import { useToolTabWords } from "../../../toolpages/frame";
import { Button } from "../../../ui";
import { Section } from "../../../settingskit";
import { useToolSwitches } from "./switches";
import { AddResult, useAddToClaude, useSetupStatus } from "../../../views/setup";
import { hiddenTabTools, toolsListWords } from "./toolsModel";
import { ToolsListView } from "./ToolsListView";
import styles from "./tools.module.css";

/** How often the `checked 40s ago` words move. */
const AGE_TICK_MS = 5000;

const INTRO =
  "Active stops or starts a tool (its processes, server, hooks and timers; settings and data stay). Show tab only hides or shows its tab; a hidden tool's page opens from its row here, and its badge shows on the row. Add to Claude Code lists a set-up tool's server and hooks in Claude Code's settings so Claude can use it; until then its row reads not added to Claude Code yet.";

/** Every registry tool's row with its switches, grouped (ds1 5.1). */
export function ToolsList() {
  const { dispatch } = useStore();
  const health = useSetupStatus();
  const now = useTicker(AGE_TICK_MS);
  const wiring = useAddToClaude();
  // The rows re-read when a re-read of the status ends (checkedAt moves), not on every answer.
  const sw = useToolSwitches(health.reload, health.checkedAt);
  const hidden = useMemo(() => hiddenTabTools([...sw.rows.values()], hasPage), [sw.rows]);
  const badges = useToolTabWords(hidden);
  const words = toolsListWords({
    rows: health.data,
    loading: health.loading,
    error: health.error ?? sw.error,
    age: health.checkedAt ? checkedAgo(health.checkedAt, now) : null,
  });
  return (
    <Section
      title="Tools"
      meta={<span className={styles.meta}>{words.meta}</span>}
      actions={
        <Button onClick={health.checkAgain} pending={health.loading || health.refreshing}>
          Check again
        </Button>
      }
    >
      <p className={styles.meta}>{INTRO}</p>
      <AddResult wiring={wiring} />
      {words.bodyLine && (
        <p className={styles.meta} role="status">
          {words.bodyLine}
        </p>
      )}
      {health.data && (
        <ToolsListView
          rows={health.data}
          sw={sw}
          addButton={wiring.runner.button()}
          onAdd={() => void wiring.add().then(health.reload)}
          badges={badges}
          pageName={(tool) => pageFor(tool)?.name ?? null}
          onOpenPage={(tool) => dispatch({ type: "openTool", tool })}
        />
      )}
    </Section>
  );
}
