// `WHAT YOU SHARE`: your join report, the email line and agents' file sharing.
import { look, NOT_BUILT_WORDS } from "../../../../../rooms";
import type { SectionProps } from "../parts";
import { AgentSharing } from "./AgentSharing";
import { JoinReport } from "./JoinReport";

export function ShareSection(props: SectionProps) {
  return (
    <div className={look.form}>
      <JoinReport {...props} />
      <p className={look.hint}>Email for sync: {NOT_BUILT_WORDS}</p>
      <AgentSharing {...props} />
    </div>
  );
}
