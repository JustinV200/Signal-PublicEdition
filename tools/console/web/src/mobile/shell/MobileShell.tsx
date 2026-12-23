// The signed-in phone page: the two status lines at the top, the open tab in
// one scrolling <main>, then what is tapped often at the bottom, in thumb
// reach: Chat's message box (on Chat), the result strip for a voice button
// (on Voice) and the tab bar. Home, Tasks and the rooms list open at their top; Chat and Voice
// follow their own end (scroll's useFollow, and keepEnd when the keyboard resizes the page).
// An open room fills <main>, which then doesn't scroll. A question (questions/) shows as a
// sheet over the bottom of the tab and its message box, above the tab bar. As a strip
// (hidden, or a room's before Show) it takes its own row between the tab and the message
// box, so only the tab shrinks.
import { useLayoutEffect, useRef, useState } from "react";
import { QuestionCell } from "../../questions";
import { ResultStrip } from "../../result";
import { useRoomsListing } from "../../rooms";
import { useStore } from "../../state";
import { ChatTab, Composer } from "../chat";
import { HomeTab } from "../home";
import { useNav } from "../nav";
import type { MobileTab } from "../nav";
import { RoomsTab } from "../rooms";
import { TasksTab } from "../tasks";
import { VoiceTab } from "../voice";
import { useKeepEnd } from "./keepEnd";
import styles from "./shell.module.css";
import { TabBar } from "./TabBar";
import { TopLine } from "./TopLine";

const FOLLOWING_TABS: ReadonlySet<MobileTab> = new Set(["chat", "voice"]);
/** How often the rooms list is read again while the page shows. */
const ROOMS_POLL_MS = 30_000;

/** Status lines / tab / message box or result strip / tab bar. */
export function MobileShell() {
  const { tab, room, go } = useNav();
  const { dispatch } = useStore();
  const scrollRef = useRef<HTMLElement>(null);
  // One read of the list, for the tab bar's words and the Rooms tab.
  const rooms = useRoomsListing({ seed: null, seedError: null, pollMs: ROOMS_POLL_MS });
  const isOnRoom = tab === "rooms" && room !== null;
  useKeepEnd(scrollRef, FOLLOWING_TABS.has(tab));
  // Held here, so a dismissed voice failure stays dismissed across a tab switch.
  const [dismissedId, setDismissedId] = useState<string | null>(null);

  // The tabs share one scroller, which would otherwise keep the last tab's offset.
  useLayoutEffect(() => {
    if (!FOLLOWING_TABS.has(tab) && scrollRef.current) scrollRef.current.scrollTop = 0;
  }, [tab]);

  // The question dialog's name button: that agent's conversation, in Chat.
  const showAgent = (agent: string | null) => {
    dispatch({ type: "target", agent });
    go("chat");
  };

  return (
    <div className={styles.shell}>
      <TopLine />
      {/* A question shows as a sheet over the bottom of this cell; its strip gets its own row above the message box. */}
      <QuestionCell dock="phone" onShowAgent={showAgent}>
        <main ref={scrollRef} className={isOnRoom ? `${styles.main} ${styles.fixed}` : styles.main}>
          <div key={isOnRoom ? room : tab}>
            {tab === "home" && <HomeTab />}
            {tab === "chat" && <ChatTab scrollRef={scrollRef} />}
            {tab === "tasks" && <TasksTab />}
            {tab === "voice" && <VoiceTab scrollRef={scrollRef} />}
            {tab === "rooms" && <RoomsTab view={rooms} />}
          </div>
        </main>
        {tab === "chat" && <Composer />}
        {tab === "voice" && <ResultStrip dismissedId={dismissedId} onDismiss={setDismissedId} />}
      </QuestionCell>
      <TabBar rooms={rooms} />
    </div>
  );
}
