// The Texts page's view (ds4 comms spec 4): the Phone block, then the conversations. A phone
// that isn't paired shows the error block with how to pair; one rcs couldn't check shows rcs's
// own words instead (pairing wouldn't fix that); a failed list shows its words. Pairing is never
// started from the page.
import { useMemo } from "react";
import { partError } from "../../../api";
import type { ListState } from "../../frame";
import { ListStateBlock } from "../../frame";
import { styles, useNow } from "../shared";
import { ConversationRow } from "./ConversationRow";
import { parseTexts } from "./parse";
import { PhoneBlock } from "./PhoneBlock";
import { unreadCount } from "./textsWords";
import rcsStyles from "./rcs.module.css";

const NOT_PAIRED = "not paired with the phone";
const PAIR_FIX = "Pair again at the PC; the daemon must be stopped first.";
const PAIR_COMMAND = "uv run --project tools/rcs --frozen --no-sync rcs pair";
const CANT_CHECK = "rcs couldn't check the phone";

/** The sheet's content. */
export function TextsView({ data, state }: { data: unknown; state: ListState }) {
  const view = useMemo(() => parseTexts(data), [data]);
  const now = useNow();
  const { phone, conversations } = view;
  let body;
  if (phone.paired !== true) {
    // A check that couldn't run (gmcli missing, timed out, failed) carries rcs's own fixed
    // message, which already says what to do; pairing again wouldn't fix it, so no pair command.
    const error =
      phone.paired === null
        ? partError(phone.message || CANT_CHECK)
        : partError(NOT_PAIRED, PAIR_FIX, PAIR_COMMAND);
    body = <ListStateBlock kind="error" name="Texts" error={error} onCheckAgain={state.refresh} />;
  } else if (view.conversationsError) {
    const error = partError(view.conversationsError);
    body = <ListStateBlock kind="error" name="Texts" error={error} onCheckAgain={state.refresh} />;
  } else if (conversations.length === 0) {
    body = state.empty;
  } else {
    body = (
      <>
        <p className={styles.summary}>
          {unreadCount(conversations)} unread of {conversations.length} conversations · 20 most
          recent · texts are read in full by Main, not here
        </p>
        <ul className={styles.rows}>
          {conversations.map((conversation, index) => (
            <ConversationRow key={index} conversation={conversation} now={now} state={state} />
          ))}
        </ul>
      </>
    );
  }
  return (
    <div className={styles.view}>
      <PhoneBlock view={view} now={now} />
      <div className={rcsStyles.list}>{body}</div>
    </div>
  );
}
