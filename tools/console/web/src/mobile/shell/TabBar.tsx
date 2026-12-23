// The bottom tab bar: Home, Chat, Tasks, Voice and, when rooms are set up, Rooms, each a 56px
// button with a shape, its word and its status words (`2 new`, `2 need you`, `stopped`).
// The open tab is filled, bold and topped with a bar, and marked
// aria-current, so it never differs by colour alone.
import type { ListingView } from "../../rooms";
import { useStore } from "../../state";
import { Mark } from "../../ui";
import { TAB_LABELS, TAB_SHAPES, TABS, useNav } from "../nav";
import { tabCounts, tabWords } from "../words";
import styles from "./shell.module.css";

/** The tabs; `rooms` is the shell's read of the rooms list. */
export function TabBar({ rooms }: { rooms: ListingView }) {
  const { state } = useStore();
  const { tab: openTab, go } = useNav();
  const { listing, error } = rooms;
  // A sum of 0 with a room unchecked isn't known to be 0.
  const counts = listing && {
    unread: listing.unread === 0 && listing.unchecked.includes("unread") ? null : listing.unread,
    toVote: listing.toVote,
    isFailed: error !== null,
  };
  const words = tabWords(tabCounts(state, counts));
  // Rooms isn't offered until a list has been read, so a PC without rooms shows four tabs.
  const shown = TABS.filter((tab) => tab !== "rooms" || listing !== null || openTab === "rooms");
  return (
    <nav className={styles.tabs} aria-label="Tabs">
      {shown.map((tab) => {
        const isOpen = tab === openTab;
        return (
          <button
            key={tab}
            type="button"
            className={isOpen ? `${styles.tab} ${styles.open}` : styles.tab}
            aria-current={isOpen ? "page" : undefined}
            onClick={() => go(tab)}
          >
            <Mark shape={TAB_SHAPES[tab]} />
            <span>{TAB_LABELS[tab]}</span>
            <span className={styles.tabWords}>
              {words[tab]}
              {words[tab] === "?" && <span className="sr-only"> couldn&apos;t check</span>}
            </span>
          </button>
        );
      })}
    </nav>
  );
}
