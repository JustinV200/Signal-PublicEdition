// The new shell's tab row (plan D5, ds1 3.3): Home, the tool tabs, Settings,
// built by tabSpecs from the store's switch rows and the tool pages (each
// tool tab is named by its page, with the words the page frame gives it).
// Each tab is status's Tab (filled, accent-bordered and bold when open; its
// key as the tooltip) with its status words. A tablist with a roving
// tabindex: Left/Right move focus along it, Home/End jump to the ends, and
// Enter or Space opens the focused tab. The tour's stop reads `◂ tour`. Under
// 720px the row is one scrolling line, so the open tab is scrolled into view.
import { Fragment, useEffect, useMemo, useRef } from "react";
import type { KeyboardEvent } from "react";
import { useStore } from "../../state";
import type { AppState, StoreAction } from "../../state";
import { nextTabIndex, Tab } from "../../status";
import { useNeedsYou } from "../../needsyou";
import { useTicker } from "../../time";
import { pageFor } from "../../toolpages";
import { useToolTabWords } from "../../toolpages/frame";
import type { ShellTab } from "./tabSpecs";
import { shellTourStops, stopTabKey, tourPosition } from "../tour/tourStops";
import { openTabKey, shellTabs } from "./tabSpecs";
import { homeNeedsYouWords, homeTabWords, settingsTabWords } from "./tabWords";
import styles from "./tabs.module.css";

/** How often Home's count re-reads a question's 930 s hide (the dock's tick). */
const TICK_MS = 15_000;

/** The store action that opens `tab`. */
export function openTabAction(tab: ShellTab): StoreAction {
  if (tab.target.kind === "tool") return { type: "openTool", tool: tab.target.tool };
  return { type: "view", view: tab.target.kind === "home" ? "home" : "system" };
}

/** A tool's page name, or null when it has no page. */
export function pageNameOf(tool: string): string | null {
  return pageFor(tool)?.name ?? null;
}

/** A tab's status words: Home's and Settings' from the store, a tool's from the frame (ds3 4). */
function wordsFor(
  tab: ShellTab,
  state: AppState,
  toolWords: ReadonlyMap<string, string>,
  now: number,
  briefCount: number,
): string | null {
  if (tab.target.kind === "home") return homeTabWords(state, now, briefCount);
  if (tab.target.kind === "settings") return settingsTabWords(state);
  return toolWords.get(tab.target.tool) || null;
}

/** The tab row; a click (or Enter / Space on a focused tab) opens the tab. */
export function ShellTabs() {
  const { state, dispatch } = useStore();
  const now = useTicker(TICK_MS);
  const rowRef = useRef<HTMLElement>(null);
  const openKey = openTabKey(state.view, state.toolPage);
  const tabs = useMemo(() => shellTabs(state.toolSwitches ?? [], pageNameOf), [state.toolSwitches]);
  const toolIds = useMemo(
    () => tabs.flatMap((tab) => (tab.target.kind === "tool" ? [tab.target.tool] : [])),
    [tabs],
  );
  const toolWords = useToolTabWords(toolIds);
  const stops = useMemo(() => shellTourStops(tabs), [tabs]);
  const tourKey =
    state.tourStop !== null && !state.helpOpen
      ? stopTabKey(
          stops[
            tourPosition(stops, { view: state.view, toolPage: state.toolPage }, state.tourStop).at
          ],
        )
      : null;
  const briefCount = useNeedsYou().data?.count ?? 0;
  const homeNeeds = homeNeedsYouWords(state, now, briefCount);

  // Under 720px the row scrolls sideways: bring the open tab into view when it changes.
  useEffect(() => {
    rowRef.current
      ?.querySelector<HTMLElement>('[role="tab"][aria-selected="true"]')
      ?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [openKey]);

  const onKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    const tabs = [...(rowRef.current?.querySelectorAll<HTMLElement>('[role="tab"]') ?? [])];
    const at = tabs.indexOf(event.target as HTMLElement);
    const next = at < 0 ? null : nextTabIndex(event.key, at, tabs.length);
    if (next === null) return;
    event.preventDefault();
    tabs[next].focus();
  };

  return (
    <nav ref={rowRef} aria-label="Tabs">
      <div role="tablist" aria-label="Tabs" onKeyDown={onKeyDown} className={styles.tabs}>
        {tabs.map((tab) => {
          const words = wordsFor(tab, state, toolWords, now, briefCount);
          return (
            <Fragment key={tab.key}>
              {/* Until the first read of the switches, nothing says which tool tabs exist. */}
              {tab.target.kind === "settings" && state.toolSwitches === null && (
                <span className={styles.loading} role="status">
                  Loading tools…
                </span>
              )}
              <Tab
                name={tab.name}
                shortcut={tab.shortcut}
                active={tab.key === openKey}
                onClick={() => dispatch(openTabAction(tab))}
                textKey={words ?? tab.key}
                isTourStop={tab.key === tourKey}
                keepsWordsNarrow={tab.target.kind === "home" && homeNeeds !== null}
              >
                {words}
              </Tab>
            </Fragment>
          );
        })}
      </div>
    </nav>
  );
}
