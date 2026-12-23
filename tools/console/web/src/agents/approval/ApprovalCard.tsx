// An Allow/Deny card (spec 7.4): which agent wants to use which tool, and
// what for, with Allow and Deny. The tool reads in words (`Mail: send`); its exact name is the tooltip. The same card shows on the desktop and the
// phone; the first answer wins, and the card goes when its
// `approval_resolved` arrives. A stale card (the call already ended) says so.
import { answerApproval } from "../../api";
import type { Approval } from "../../api";
import { CardMarkNote } from "../mark";
import { Button } from "../../ui";
import styles from "./approval.module.css";
import { StateLabel } from "../StateLabel";
import { toolWords } from "./toolWords";
import { useAgentCall } from "../useAgentCall";

const WAITING = { word: "needs your OK", shape: "diamond", tone: "attention" } as const;
const STALE_WORDS = "This request already ended, so the answer wasn't used.";

interface ApprovalCardProps {
  approval: Approval;
  /** The asking agent's name; its id when it isn't in the tree. */
  agentName: string;
  /** The room mark's line (`cardNote`); none for an unmarked agent. */
  note?: string | null;
}

/** One waiting approval with Allow and Deny. */
export function ApprovalCard({ approval, agentName, note }: ApprovalCardProps) {
  const call = useAgentCall();
  const answer = (allow: boolean) =>
    call.run(async () => {
      if (!(await answerApproval(approval.id, allow))) throw new Error(STALE_WORDS);
    });
  return (
    <section className={styles.approval} aria-label="Approval needed">
      {/* Phone widths only: who and what, one line, above Allow and Deny. */}
      <p className={styles.summary} aria-hidden="true">
        {agentName}: {toolWords(approval.tool)}
        {approval.description && ` - ${approval.description}`}
      </p>
      <header className={styles.approvalHead}>
        <StateLabel look={WAITING} />
        <span>
          <strong>{agentName}</strong> wants to use a tool
        </span>
      </header>
      <dl className={styles.facts}>
        <dt>Tool</dt>
        <dd title={approval.tool}>{toolWords(approval.tool)}</dd>
        {approval.repo && (
          <>
            <dt>Working in</dt>
            <dd>{approval.repo}</dd>
          </>
        )}
      </dl>
      {approval.description && <p className={styles.preview}>{approval.description}</p>}
      <div className={styles.actions}>
        {/* Inside the row of buttons, so it stays above them at phone widths too. */}
        <CardMarkNote note={note} />
        <Button primary pending={call.isPending} onClick={() => answer(true)}>
          Allow
        </Button>
        <Button pending={call.isPending} onClick={() => answer(false)}>
          Deny
        </Button>
        <span className={styles.hint}>Nothing runs until you choose.</span>
      </div>
      {call.error && (
        <p role="alert" className={styles.cardError}>
          Not answered: {call.error}
        </p>
      )}
    </section>
  );
}
