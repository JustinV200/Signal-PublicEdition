// The Audio hub's view (ds6 spec 1): `Reading Audio hub…` until the shell's first state, then
// the state row, the feed and the devices block. An events page: the row and feed read the
// shell's SSE voice state, so nothing here runs a CLI; only the devices block reads on request.
import { ListStateBlock } from "../../frame";
import type { EventsData, ListState } from "../../frame";
import { DevicesBlock } from "./devices/DevicesBlock";
import { VoiceFeed } from "./VoiceFeed";
import { VoiceStateRow } from "./VoiceStateRow";
import styles from "./audiohub.module.css";

/** The view's content. */
export function VoiceView({ data, state }: { data: EventsData; state: ListState }) {
  const { app } = data;
  if (!app.server) {
    return <ListStateBlock kind="loading" name="Audio hub" />;
  }
  return (
    <div className={styles.view}>
      <VoiceStateRow voice={app.server.voice} />
      <VoiceFeed feed={app.voiceFeed} startedBy={app.server.voice.startedBy} empty={state.empty} />
      <DevicesBlock />
    </div>
  );
}
