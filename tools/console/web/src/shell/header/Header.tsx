// The new shell's header (ds1 3.2, 3.3): the title row (the brand, the FULL
// AUTO badge while full auto is on, the connection in words, the usage readout
// on the right and Help) over the tab row. Frosted where the theme sets the
// frost tokens, with a rule under it.
import { Fragment } from "react";
import { useStore } from "../../state";
import { connectionWords, FullAutoBadge, HeaderBrand } from "../../status";
import { useTicker } from "../../time";
import { Button } from "../../ui";
import { ShellTabs } from "../tabs/ShellTabs";
import styles from "./header.module.css";
import { UsageReadout } from "./UsageReadout";

const TICK_MS = 1000;

/** The header; Help toggles the band under it. */
export function Header() {
  const { state, dispatch } = useStore();
  const now = useTicker(TICK_MS);
  const connection = connectionWords(state, now);

  return (
    <header className={styles.bar}>
      <div className="frame">
        <div className={styles.titleRow}>
          <HeaderBrand />
          <FullAutoBadge />
          <span className={styles.connection} title={connection.title}>
            <span key={connection.key} className={connection.warn ? styles.warn : undefined}>
              {connection.parts.map((part, index) => (
                <Fragment key={index}>
                  {index > 0 && <span className={styles.sep}> · </span>}
                  {part}
                </Fragment>
              ))}
            </span>
          </span>
          {/* The live region speaks the state without its clock, so it isn't re-read every second. */}
          <span role="status" className="sr-only">
            {connection.spoken}
          </span>
          <UsageReadout now={now} />
          <span className={styles.help}>
            <Button
              expanded={state.helpOpen}
              onClick={() => dispatch({ type: "help", open: !state.helpOpen })}
            >
              {state.helpOpen ? "Close help" : "? Help"}
            </Button>
          </span>
        </div>
        <ShellTabs />
      </div>
    </header>
  );
}
