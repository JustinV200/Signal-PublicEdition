// "What you agree to", for joining and for opting in (spec 6.2). The confirm button arms only
// after the summary has been on screen for a moment, and never takes focus by itself.
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import type { RoomSummary } from "../../../../../api/rooms";
import { ActionLine, look, MODE_NAMES, plainName, WarnText } from "../../../../../rooms";
import type { RoomAction } from "../../../../../rooms";
import { Button } from "../../../../../ui";
import { EmailConsent } from "../../shared";
import { AllowsList } from "./AllowsList";
import { MemberList } from "./MemberList";
import { ReportTicks, RoomFacts } from "./RoomFacts";
import { ARM_MS, confirmBlock, showsTrust } from "./summaryState";
import type { SummaryForm, SummaryState } from "./summaryState";
import { TrustPanel } from "./TrustPanel";

export interface SummaryViewProps {
  purpose: "join" | "opt_in";
  /** With a summary shown. */
  state: SummaryState;
  onForm(form: SummaryForm): void;
  /** First, in 600. */
  notice?: ReactNode;
  action: RoomAction;
  /** Called only when confirmBlock is null at the click. */
  onConfirm(): void;
  onCancel(): void;
  /** Default "Cancel". */
  cancelLabel?: string;
}

/** The time the button's state is worked out at; moves on once the summary has armed. */
function useArmClock(shownAt: number): number {
  const [now, setNow] = useState(() => performance.now());
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    // A timer may fire early: set it again while any time is left.
    const check = () => {
      const left = shownAt + ARM_MS - performance.now();
      if (left > 0) timer = setTimeout(check, left);
      else setNow(performance.now());
    };
    check();
    return () => clearTimeout(timer);
  }, [shownAt]);
  return now;
}

const headingOf = (purpose: "join" | "opt_in", { name, mode }: RoomSummary) =>
  purpose === "join"
    ? `Join ${plainName(name)}?`
    : `Raise ${plainName(name)} to ${MODE_NAMES[mode]} for you?`;

export function SummaryView(props: SummaryViewProps): ReactNode {
  const { purpose, state, onForm, notice, action, onConfirm, onCancel } = props;
  const { shown, form } = state;
  const shownAt = shown?.shownAt ?? 0;
  const now = useArmClock(shownAt);
  const noticeRef = useRef<HTMLParagraphElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  // To words, never the button: a held Enter or a second click then confirms nothing.
  useEffect(() => (noticeRef.current ?? headingRef.current)?.focus(), [shownAt]);
  if (!shown) return null;
  const { summary } = shown;
  const block = confirmBlock(purpose, state, now);
  const confirm = () => {
    if (confirmBlock(purpose, state, performance.now()) === null) onConfirm();
  };

  return (
    <div className={look.form}>
      {notice && (
        <p ref={noticeRef} tabIndex={-1} className={look.lead}>
          {notice}
        </p>
      )}
      <h3 ref={headingRef} tabIndex={-1}>
        {headingOf(purpose, summary)}
      </h3>
      <RoomFacts summary={summary} />
      {purpose === "join" && (
        <ReportTicks ticks={form.ticks} onChange={(ticks) => onForm({ ...form, ticks })} />
      )}
      <AllowsList allows={summary.allows} />
      <MemberList members={summary.members} />
      {purpose === "join" && (
        <p className={look.line}>
          <WarnText>Joining shares your IP address with members.</WarnText>
        </p>
      )}
      {showsTrust(summary) && (
        <TrustPanel
          isTrusted={form.isTrusted}
          onChange={(isTrusted) => onForm({ ...form, isTrusted })}
        />
      )}
      {purpose === "join" && (
        <EmailConsent draft={form.email} onChange={(email) => onForm({ ...form, email })} />
      )}
      <div className={look.buttons}>
        <Button
          primary
          awaitsInput={block !== null}
          offReason={block ?? undefined}
          pending={action.isPending}
          onClick={confirm}
        >
          {purpose === "join" ? "Join" : "Opt in"}
        </Button>
        <Button onClick={onCancel}>{props.cancelLabel ?? "Cancel"}</Button>
      </div>
      {block && <p className={look.reason}>{block}</p>}
      <ActionLine action={action} />
    </div>
  );
}
