// A member row's buttons. A reason several of them share is said once, after the last.
import { look } from "../../../../../rooms";
import { Button } from "../../../../../ui";
import type { ActionId, MemberAction } from "./memberActions";

/** The buttons that open a row under the member. */
export type Editor = "grants" | "powers" | "invite";

export const isEditor = (id: ActionId): id is Editor =>
  id === "grants" || id === "powers" || id === "invite";

interface RowButtonsProps {
  actions: MemberAction[];
  editor: Editor | null;
  isPending: boolean;
  onPick(id: ActionId): void;
}

export function RowButtons({ actions, editor, isPending, onPick }: RowButtonsProps) {
  return (
    <div className={`${look.acts} ${look.under}`}>
      {actions.map(({ id, label, offReason }, index) => (
        <span key={id} data-action={id}>
          <Button
            offReason={offReason ?? undefined}
            pending={isPending && !isEditor(id)}
            expanded={isEditor(id) ? editor === id : undefined}
            onClick={() => onPick(id)}
          >
            {label}
          </Button>
          {offReason && !actions.slice(index + 1).some((next) => next.offReason === offReason) && (
            <span className={look.reason}> {offReason}</span>
          )}
        </span>
      ))}
    </div>
  );
}
