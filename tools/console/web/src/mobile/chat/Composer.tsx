// Chat's bottom block, in thumb reach: the waiting Allow/Deny cards (pinned
// above the box, outside the log's scroller), the quick asks (`Brief me`, `What
// needs me?`, each sent at once), the message box, Stop & send (while the
// targeted agent is mid-turn) and Send. Text goes to the agent picked in the
// agent list (main by default). The draft lives in nav, so Reply can open Chat
// with the task named in it; the box then takes focus with the caret at the end.
import { useEffect, useRef } from "react";
import { ApprovalList } from "../../agents";
import { agentLabel, targetAgent, useStore } from "../../state";
import { Button, isStarterOnly, STARTER_ONLY_REASON } from "../../ui";
import { useNav } from "../nav";
import styles from "./chat.module.css";
import { MessageBox } from "./MessageBox";

const BOX_ID = "mobile-message";
const EMPTY_REASON = "type a message first";
/** Sent as typed; "brief me" is what the brief answers to. */
const QUICK_ASKS: ReadonlyArray<{ label: string; text: string }> = [
  { label: "Brief me", text: "brief me" },
  { label: "What needs me?", text: "What needs me?" },
];

/** The quick asks, the message box and Send. */
export function Composer() {
  const { state, sender } = useStore();
  const { draft, setDraft, starter, wantsFocus, focusTaken } = useNav();
  const boxRef = useRef<HTMLTextAreaElement>(null);
  const target = targetAgent(state.agents);
  const targetName = agentLabel(target);
  const to = state.agents.target;

  // Reply's prefill: focus the box with the caret after `Re "<task>": `.
  useEffect(() => {
    const box = boxRef.current;
    if (!wantsFocus || !box) return;
    box.focus();
    box.setSelectionRange(box.value.length, box.value.length);
    focusTaken();
  }, [wantsFocus, focusTaken]);

  // `stop` is Stop & send: the running turn is cut and this goes at once.
  const sendDraft = (stop = false) => {
    const text = draft.trim();
    if (!text || isStarterOnly(text, starter)) return;
    void sender.send(text, { agent: to, stop });
    setDraft("");
  };

  const hasNoQuestion = isStarterOnly(draft, starter);
  const emptyReason = draft.trim() ? undefined : EMPTY_REASON;
  const waitReason = hasNoQuestion ? STARTER_ONLY_REASON : emptyReason;
  return (
    <div className={`frame ${styles.composer}`}>
      {/* Waiting approvals sit above the box, outside the log's scroller: Allow and Deny show on load and never slide under the agent head. */}
      <div className={styles.pinned}>
        <ApprovalList />
      </div>
      <div className={styles.asks}>
        {QUICK_ASKS.map((ask) => (
          <Button key={ask.text} onClick={() => void sender.send(ask.text, { agent: to })}>
            {ask.label}
          </Button>
        ))}
      </div>
      <MessageBox
        id={BOX_ID}
        label={`Message ${targetName}`}
        value={draft}
        onChange={setDraft}
        placeholder={`Message ${targetName}…`}
        boxRef={boxRef}
        send={{ onClick: () => sendDraft(), quietReason: waitReason }}
      >
        {hasNoQuestion && <p className={styles.hint}>{STARTER_ONLY_REASON}</p>}
        {(target?.state === "working" || target?.state === "asking") && (
          <Button onClick={() => sendDraft(true)} quietReason={waitReason} awaitsInput>
            Stop &amp; send
          </Button>
        )}
      </MessageBox>
    </div>
  );
}
