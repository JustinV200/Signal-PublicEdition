// What Reply types into Chat's message box for a task that needs the owner,
// so Claude can tell which task the answer is for. The name can quote outside text, so it
// goes in sealed (state's sealPrompt).
import { sealPrompt } from "../../state";

/**
 * @param taskName The task's name as the orchestrator reported it.
 * @returns `Re "<task name>": ` with the name sealed, ready for the owner's answer after it.
 */
export function replyPrefill(taskName: string): string {
  return `Re "${sealPrompt(taskName)}": `;
}
