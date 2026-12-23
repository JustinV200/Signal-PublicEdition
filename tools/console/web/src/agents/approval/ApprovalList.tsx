// Every approval still waiting, whichever agent asked: a request from a
// manager that isn't the one shown must not go unseen.
import { askerName, findAgent, useStore } from "../../state";
import { cardNote } from "../mark";
import { ApprovalCard } from "./ApprovalCard";

/** The waiting Allow/Deny cards, oldest first. */
export function ApprovalList() {
  const { state } = useStore();
  const { approvals, tree } = state.agents;
  return approvals.map((approval) => {
    // An agent missing from the tree is named by its id rather than mistaken for main.
    const name = askerName(tree, approval.agent);
    const note = cardNote(findAgent(tree, approval.agent || null));
    return <ApprovalCard key={approval.id} approval={approval} agentName={name} note={note} />;
  });
}
