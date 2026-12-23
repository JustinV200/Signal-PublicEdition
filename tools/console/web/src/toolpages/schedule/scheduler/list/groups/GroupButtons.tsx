// A tool group's buttons: Run now (when exactly one part can), Pause all or Resume all, and
// Remove, which asks in place and names every part it removes. Each acts on the group's visible
// parts through the existing per-row verbs (`actAll`), so each part keeps its own refusal words.
import { useState } from "react";
import { Button, ConfirmInPlace } from "../../../../../ui";
import { groupPlan, groupRemoveQuestion } from "../../data/groups";
import type { ToolGroup } from "../../data/groups";
import { isPending } from "../buttons/props";
import type { RowActions } from "../hooks/useRowActions";

/** The group's buttons. */
export function GroupButtons({ group, actions }: { group: ToolGroup; actions: RowActions }) {
  const [isConfirming, setIsConfirming] = useState(false);
  const plan = groupPlan(group);
  if (isConfirming) {
    return (
      <ConfirmInPlace
        question={groupRemoveQuestion(group, plan.removeTargets)}
        onYes={async () => {
          await actions.actAll(plan.removeTargets, "remove");
          setIsConfirming(false);
        }}
        onNo={() => setIsConfirming(false)}
      />
    );
  }
  const { runPart } = plan;
  const isOn = (...verbs: string[]) => group.parts.some((p) => isPending(actions, p, ...verbs));
  return (
    <>
      {runPart && (
        <Button
          pending={isPending(actions, runPart, "run")}
          onClick={() => void actions.act(runPart, "run")}
        >
          Run now
        </Button>
      )}
      <Button
        quietReason={plan.pauseReason}
        pending={isOn("pause", "resume")}
        onClick={() => void actions.actAll(plan.pauseTargets, plan.pauseVerb)}
      >
        {plan.pauseVerb === "pause" ? "Pause all" : "Resume all"}
      </Button>
      <Button
        quietReason={plan.removeReason}
        pending={isOn("remove")}
        onClick={() => setIsConfirming(true)}
      >
        Remove
      </Button>
    </>
  );
}
