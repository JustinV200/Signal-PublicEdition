// `I run asks for this room`. Turning it on opens this PC's desktop dialog; off goes at once.
// `Not chosen yet` is only said when a read said so.
import { setAccess } from "../../../../../api/rooms";
import type { RoomAccess } from "../../../../../api/rooms";
import { ActionLine, look, refreshRoom, useRoomAction } from "../../../../../rooms";
import { Button, Switch } from "../../../../../ui";
import { knownOf, mayBeOn, NotKnown, TakeBack } from "../form";
import type { SectionProps } from "../parts";

const LABEL = "I run asks for this room";
const GIVES = "On: other members' asks run on this PC, on your Claude plan.";
const HINT = "Off: you can still chat and ask.";

const nowWords = (contributing: boolean | null) =>
  contributing === null
    ? "Couldn't tell if your PC runs them now."
    : contributing
      ? "Your PC runs them now."
      : "Your PC doesn't run them now.";

interface ChoiceProps {
  access: RoomAccess;
  blockedWhy: string | null;
  isPending: boolean;
  turn(on: boolean): void;
}

/** The switch once chosen; before that, words and the button that says yes. */
function Choice({ access, blockedWhy, isPending, turn }: ChoiceProps) {
  const { contribute, contributing } = access;
  if (contribute === null) {
    return (
      <>
        <p className={look.line}>Not chosen yet. {nowWords(contributing)}</p>
        <p className={look.hint}>{GIVES}</p>
        <div className={look.buttons}>
          <Button
            offReason={blockedWhy ?? undefined}
            pending={isPending}
            onClick={() => turn(true)}
          >
            Run asks here…
          </Button>
        </div>
      </>
    );
  }
  const why = contribute ? undefined : (blockedWhy ?? undefined);
  return (
    <>
      <div className={look.line}>
        <span>{LABEL}</span>
        <Switch
          label={LABEL}
          isOn={contribute}
          disabledReason={isPending ? "working" : why}
          onChange={turn}
        />
      </div>
      <p className={look.hint}>{GIVES}</p>
      {contribute && contributing === false && (
        <p className={look.line}>On, but not in use: who runs asks is set by the room.</p>
      )}
    </>
  );
}

export function RunsAsks({ room, settings, blockedWhy, isIdle }: SectionProps) {
  const known = knownOf(settings, "access");
  const action = useRoomAction();
  const reread = () => refreshRoom(room.id);
  const access = known.kind === "known" && !isIdle ? known.value : null;
  const turn = async (on: boolean) => {
    await action.run(() => setAccess(room.id, { contribute: on }), { lead: "Not changed" });
    reread();
  };
  return (
    <div className={look.field}>
      {!isIdle && <NotKnown known={known} what="what the agent may use" onRetry={reread} />}
      {access && (
        <Choice
          access={access}
          blockedWhy={blockedWhy}
          isPending={action.isPending}
          turn={(on) => void turn(on)}
        />
      )}
      {!isIdle && <p className={look.hint}>{HINT}</p>}
      {blockedWhy && access && !access.contribute && <p className={look.reason}>{blockedWhy}</p>}
      <ActionLine action={action} usesDialog={!access?.contribute} />
      <TakeBack
        label="Don't run them"
        done="Your PC won't run other members' asks."
        // The switch does this job while it shows; before a choice there is none.
        isOffered={
          access
            ? access.contribute === null
            : mayBeOn(
                known,
                (a) => a.contribute === false || (a.contribute === null && a.contributing !== true),
              )
        }
        run={() => setAccess(room.id, { contribute: false })}
        onSettled={reread}
      />
    </div>
  );
}
