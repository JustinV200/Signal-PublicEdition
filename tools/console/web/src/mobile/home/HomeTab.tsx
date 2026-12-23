// The phone page's Home: what an owner who is away checks first. The YOU
// block with Away/Here (the desktop's AwayControl, the same POST /api/away),
// what needs the owner with Reply, one row each for Claude, Chat, Tasks and Voice
// that opens its tab, throttled mode's switch, the devices and the look (both collapsed), and the
// desktop's Full auto switch with its warning before it turns on.
import { useStore } from "../../state";
import { AwayControl } from "../../views/devices";
import { FullAutoSection } from "../../settingskit";
import { ThrottledControl } from "../../throttled";
import { DevicesBlock } from "./DevicesBlock";
import styles from "./home.module.css";
import { LookBlock } from "./LookBlock";
import { NeedsYouList } from "./NeedsYouList";
import { SummaryRows } from "./SummaryRows";

// The new away state comes back on the event stream within a second, so the
// block has nothing of its own to update.
function ignoreAwayReply(): void {}

/** The Home tab. */
export function HomeTab() {
  const { state } = useStore();
  return (
    <div className={`frame view ${styles.home}`}>
      <AwayControl away={state.server?.away ?? null} onChange={ignoreAwayReply} />
      <NeedsYouList />
      <SummaryRows />
      <ThrottledControl />
      <DevicesBlock />
      <LookBlock />
      <FullAutoSection />
    </div>
  );
}
