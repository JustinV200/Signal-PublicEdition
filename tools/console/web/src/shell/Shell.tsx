// The new shell (plan D2, ds1 3): the header (title row over the tab row),
// the band under it (the server-down notice, Help and the tour bar; outside the
// scroller, empty while none shows) and
// `main` with the page the view picks: Home (which fills `main` and scrolls
// inside itself), Settings (through settings/index.tsx) or a tool's page
// (through toolpages). A page switch fades the incoming page in (the first
// paint doesn't animate) and opens it at its top. The question dialog sits in
// Home's pinned stack, or docks bottom right of `main` on the other pages.
import { useLayoutEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { QuestionCell } from "../questions";
import { SettingsPage } from "../settings";
import { useStore } from "../state";
import { Header } from "./header/Header";
import { ShellHelp } from "./help/ShellHelp";
import { Home } from "./home/Home";
import { useShellKeys } from "./keys/useShellKeys";
import styles from "./shell.module.css";
import { openTabKey, shellPage } from "./tabs/tabSpecs";
import { useNeedsYouFeed } from "../needsyou";
import { useRoomNotices } from "../toolpages/comms/rooms/notify";
import { useToolSwitchRows } from "./tabs/useToolSwitchRows";
import { ShellTourBar } from "./tour/ShellTourBar";
import { ToolPageMount } from "./ToolPageMount";

/**
 * Header / band / the page.
 *
 * @param notice The server-down notice, from app (shell can't import app); shown first in the band.
 */
export function Shell({ notice }: { notice?: ReactNode }) {
  const { state, dispatch } = useStore();
  const page = shellPage(state.view);
  const pageKey = openTabKey(state.view, state.toolPage);
  const scrollRef = useRef<HTMLElement>(null);
  useShellKeys();
  useToolSwitchRows(page);
  useNeedsYouFeed();
  useRoomNotices();

  // Settings and tool pages share one scroller, which would otherwise keep the last page's offset.
  useLayoutEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = 0;
  }, [pageKey]);

  const [seenKey, setSeenKey] = useState(pageKey);
  const [hasSwitched, setHasSwitched] = useState(false);
  if (seenKey !== pageKey) {
    setSeenKey(pageKey);
    setHasSwitched(true);
  }
  const isHome = page === "home";
  // The question dialog's name button: that agent's conversation, on Home.
  const showAgent = (agent: string | null) => {
    dispatch({ type: "target", agent });
    dispatch({ type: "view", view: "home" });
  };

  return (
    <>
      <Header />
      {/* Always rendered, empty while nothing shows, so the grid keeps its rows. */}
      <div className={styles.band}>
        {notice}
        <ShellHelp />
        <ShellTourBar />
      </div>
      {/* Home holds the question dialog in its own pinned stack; the other pages get it here. */}
      <QuestionCell
        dock={isHome ? null : "desk"}
        className={isHome ? styles.homeCell : undefined}
        onShowAgent={showAgent}
      >
        <main ref={scrollRef} className={isHome ? styles.mainFilled : styles.main}>
          <div
            key={pageKey}
            className={[hasSwitched && "anim-view", isHome && styles.fill]
              .filter(Boolean)
              .join(" ")}
          >
            {isHome && <Home />}
            {page === "settings" && <SettingsPage />}
            {page === "tool" && <ToolPageMount />}
          </div>
        </main>
      </QuestionCell>
    </>
  );
}
