// The room agent's model and who runs asks, each with its own Save.
import { look } from "../../../../../rooms";
import type { SectionProps } from "../parts";
import { ModelPick } from "./ModelPick";
import { PayerChoice } from "./PayerChoice";

export function AgentSection(props: SectionProps) {
  const { room, blockedWhy } = props;
  const denied =
    blockedWhy ?? (room.you.canAct.settings ? null : "Owner, managers or settings grant only");
  return (
    <>
      {denied && <p className={look.reason}>{denied}</p>}
      <ModelPick {...props} denied={denied} />
      <PayerChoice {...props} denied={denied} />
    </>
  );
}
