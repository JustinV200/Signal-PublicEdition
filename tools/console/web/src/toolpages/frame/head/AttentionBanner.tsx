// The attention banner (ds3 frame spec 3.2), shown only when the tool needs the
// owner: Down (with the fix and its command), not added to Claude Code, Off, or
// Not set up. The lead is bold with a mark, the line says what to do, and one
// button does it: Fix and Set up open the wizard, Open Settings > Tools opens
// Settings, and Add to Claude Code runs `setup wire` (the same route the wizard
// uses). The banner never runs the other setup commands itself.
import type { ToolHealth } from "../../../api";
import { Button, Mark } from "../../../ui";
import type { MarkShape } from "../../../ui";
import { useStore } from "../../../state";
import { ADD_TO_CLAUDE, HealthFix, toolItem } from "../../../views/setup";
import type { AddToClaude } from "../../../views/setup";
import type { BannerKind } from "./bannerFor";
import styles from "./head.module.css";

interface AttentionBannerProps {
  kind: BannerKind;
  tool: string;
  /** The tool's short name. */
  name: string;
  row: ToolHealth | null;
  /** The `setup wire` runner, for its button's look. */
  wiring: AddToClaude;
  /** Runs `setup wire` (the frame then reads the status again). */
  onAdd: () => void;
}

interface Words {
  mark: MarkShape;
  lead: string;
  line: string;
}

/** `Down · <the check's words>`. */
function downLead(row: ToolHealth | null): string {
  const words = row ? toolItem(row).words : "";
  return words ? `Down · ${words}` : "Down";
}

/** The lead and the line for a banner. */
function wordsFor(kind: BannerKind, name: string, row: ToolHealth | null): Words {
  switch (kind) {
    case "down":
      return { mark: "cross", lead: downLead(row), line: "" };
    case "notWired":
      return {
        mark: "half",
        lead: "Set up, not added to Claude Code yet",
        line: `Claude Code can't use ${name} until it's added.`,
      };
    case "off":
      return {
        mark: "square",
        lead: "Off · its tab is hidden and agents can't call it.",
        line: "Switched off in Settings > Tools. Settings, data and setup are kept.",
      };
    case "notSetUp":
      return { mark: "ring", lead: "Not set up", line: "Set it up and this page fills in." };
  }
}

/** The banner for `kind`. */
export function AttentionBanner({ kind, tool, name, row, wiring, onAdd }: AttentionBannerProps) {
  const { dispatch } = useStore();
  const words = wordsFor(kind, name, row);
  const isDown = kind === "down";
  const openSetup = () =>
    dispatch({ type: "openSetup", tool, ...(isDown && row ? { check: row } : {}) });
  const openSettings = () => dispatch({ type: "view", view: "system" });
  const item = row && isDown ? toolItem(row) : null;
  return (
    <section
      className={`panel ${styles.banner} ${isDown ? styles.bannerDown : ""}`}
      aria-label="Needs attention"
    >
      <p className={styles.lead}>
        <Mark shape={words.mark} /> {words.lead}
      </p>
      {words.line && <p>{words.line}</p>}
      {item && (item.fix || item.command) && <HealthFix fix={item.fix} command={item.command} />}
      <div className={styles.bannerButtons}>
        {kind === "notWired" && (
          <Button primary onClick={onAdd} {...wiring.runner.button()}>
            {ADD_TO_CLAUDE}
          </Button>
        )}
        {isDown && <Button onClick={openSetup}>Fix</Button>}
        {kind === "notSetUp" && <Button onClick={openSetup}>Set up</Button>}
        {kind === "off" && <Button onClick={openSettings}>Open Settings &gt; Tools</Button>}
      </div>
    </section>
  );
}
