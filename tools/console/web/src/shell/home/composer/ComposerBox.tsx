// The composer's layout and Send (ds1 4.3, ds2 4): the Skills button, the box,
// Stop & send while the target is working, and Send. The box grows 1 to 8 rows, then
// scrolls; Enter sends, Shift+Enter breaks a line, Up / Down on an empty box
// recall sent messages (Home only). Skills opens a listbox of skills above the box; a `/`
// at the start of the box opens the same sheet with commands too. A draft that
// reads `/name args` goes to the target as a command, never as plain text.
// Under 720px the box takes its own row, Skills and the send buttons the one
// under it, and the placeholder drops its `/` hint (it stays the tooltip), as it does
// while Stop & send shows. The draft lives in a box store (draft/), so it
// outlives the component; a room's is locked while its send is out.
import { useId, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import type { KeyboardEvent } from "react";
import { INPUT_ID, useAutoGrow, useHistoryRecall } from "../../../input";
import { Button } from "../../../ui";
import styles from "./composer.module.css";
import { ComposerNotice } from "./ComposerNotice";
import type { KeyMove } from "./composerKeys";
import { boxFor } from "./draft/boxStore";
import { isLocked } from "./draft/rules";
import { useComposerMenu } from "./menu/useComposerMenu";
import { Popover, optionId } from "./menu/Popover";
import { usePopRows } from "./menu/usePopRows";
import type { CommandChoice, CommandMessage, ComposerMessage } from "./seam";
import type { CommandSource, ComposerTarget } from "./seam";
import { SendFailure } from "./send/SendFailure";
import { draftMessage, isPickLive, parseSlashDraft } from "./send/slashDraft";
import { useSend } from "./send/useSend";
import { WhichSkill } from "./send/WhichSkill";
import { useIsNarrow } from "./useIsNarrow";

const MAX_ROWS = 8;
/** Home has no `draftKey` of its own; a room's key starts with its hex id, never this. */
const HOME_DRAFT_KEY = "home";
const EMPTY_DRAFT_REASON = "type a message first";
const COMMAND_STOP_REASON = "Commands run with Send";
const SENDING_REASON = "wait for the send to finish";
const SENDING_STATUS = "Sending…";
const STOP_SEND_TITLE = "Cuts the running turn and sends this now";
const STOP_EMPTY_REASON =
  "type a message first: Stop & send cuts the running turn and sends it now";

interface ComposerBoxProps {
  target: ComposerTarget;
  source: CommandSource;
  /** Home's own box: it takes the shared input id and remembers what was sent. */
  isHome: boolean;
}

/** A typed `/name` waiting for the sender to say which one. */
interface Asked {
  message: CommandMessage;
  choices: CommandChoice[];
}

/** The composer at the foot of a sheet. */
export function ComposerBox({ target, source, isHome }: ComposerBoxProps) {
  const { name: targetName, isWorking } = target;
  const offReason = target.offReason ?? undefined;
  const box = boxFor(target.draftKey ?? HOME_DRAFT_KEY);
  const state = useSyncExternalStore(box.subscribe, box.get, box.get);
  const { draft, picked, problem, pending } = state;
  const locked = isLocked(state, isHome);
  const setDraft = (text: string) => box.set({ draft: text });
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const composerRef = useRef<HTMLDivElement>(null);
  const recall = useHistoryRecall(draft, setDraft);
  useAutoGrow(textareaRef, draft, MAX_ROWS);
  const popId = useId();
  const popRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLSpanElement>(null);
  const sendOut = useSend(target, box);
  const reasonId = useId();
  const statusId = useId();
  const [asked, setAsked] = useState<Asked | null>(null);
  const onEdit = () => {
    setAsked(null);
    target.typed?.();
  };
  const menuOptions = { box, isHome, textareaRef, source, onEdit };
  const m = useComposerMenu({ ...menuOptions, popRef, listRef, buttonRef });
  const { kind } = m.menu;
  const popRows = usePopRows({
    open: kind !== null,
    total: m.total,
    hasMoreLine: kind === "slash",
    pop: popRef,
    list: listRef,
    composer: composerRef,
    deps: source.status,
  });
  useLayoutEffect(() => {
    if (kind === "skills") listRef.current?.focus({ preventScroll: true });
  }, [kind, listRef]);

  const isCommand = parseSlashDraft(draft) !== null;
  // Under 720px the hint would wrap the box to three rows, so it moves to the tooltip. It also
  // goes while Stop & send shows: the box is then too narrow for it and it would be cut off.
  const hint = `${target.placeholder} (/ for ${target.slashOffers ?? "skills and commands"})`;
  const placeholder = useIsNarrow() || isWorking ? target.placeholder : hint;

  const deliver = async (message: ComposerMessage) => {
    if (target.offReason !== null) return;
    setAsked(null);
    // A room's box locks: close its list, and focus now, so a slow reply never pulls focus back.
    if (!isHome) {
      m.close();
      textareaRef.current?.focus();
    }
    if (!(await sendOut(message)) || !isHome) return;
    if (!target.isPrivate) recall.remember(message.text);
    m.close();
    textareaRef.current?.focus();
  };

  // `stop` is Stop & send: the running turn is cut and this goes at once.
  const send = async (stop = false) => {
    const text = draft.trim();
    if (!text || pending || target.offReason !== null) return;
    const message = draftMessage(text, picked, stop);
    if (message.kind === "command" && !message.row) {
      const choices = source.choicesFor(message.name);
      if (choices.length > 1) return setAsked({ message, choices });
    }
    await deliver(message);
  };

  const recallBy = (move: KeyMove) =>
    move === "recallOlder" ? recall.recallOlder() : move === "recallNewer" && recall.recallNewer();

  // The menu takes its own keys; what it leaves is Enter (send) and Up / Down (recall).
  const onKey = (event: KeyboardEvent, inList: boolean) => {
    const move = m.onKey(event, inList);
    if (move === "send") {
      event.preventDefault();
      // A held Enter sends once: a kept draft would otherwise go again on each repeat.
      if (!event.repeat) void send();
    } else if (isHome && recallBy(move)) {
      // A room box never recalls: the history is Home's, and others read a room.
      event.preventDefault();
    }
  };

  const isComboOpen = kind === "slash" || kind === "models";
  const emptyReason = draft.trim() ? undefined : EMPTY_DRAFT_REASON;
  const lockedReason = locked ? SENDING_REASON : undefined;
  const stopReason =
    lockedReason ?? (emptyReason ? STOP_EMPTY_REASON : isCommand ? COMMAND_STOP_REASON : undefined);
  // While the agent works Send only queues; say so, with the box empty or not.
  const queuedWords = `${targetName} is working: Send queues this until its turn ends (Stop & send cuts in)`;
  const sendReason =
    emptyReason && isWorking
      ? `${EMPTY_DRAFT_REASON}: while ${targetName} works, Send queues it until the turn ends`
      : emptyReason;
  const asking = asked && asked.message.text === draft.trim() && !picked ? asked : null;
  const pickedLine = !asking && isPickLive(draft, picked) ? (picked?.line ?? null) : null;
  const error = problem && !problem.retry ? problem.words : null;
  const describedBy = [
    target.describedBy,
    offReason && !error && reasonId,
    locked && statusId,
  ].filter(Boolean);
  return (
    <div className={styles.composer} ref={composerRef}>
      <ComposerNotice error={error} line={offReason ?? pickedLine} lineId={reasonId} />
      {asking && (
        <WhichSkill
          name={asking.message.name}
          choices={asking.choices}
          offReason={offReason}
          onChoose={(choice) => void deliver({ ...asking.message, row: choice.row })}
        />
      )}
      {/* One grid cell for the button and any caption it adds; empty for a private job. */}
      <span ref={buttonRef}>
        {!target.isPrivate && (
          <Button
            popup="listbox"
            controls={popId}
            expanded={kind === "skills"}
            quietReason={lockedReason}
            onClick={m.toggleSkills}
          >
            Skills <span aria-hidden="true">▾</span>
          </Button>
        )}
      </span>
      <div className={styles.boxCell}>
        {kind && (
          <Popover
            id={popId}
            kind={kind}
            groups={m.groups}
            selected={m.selected}
            status={source.status}
            error={source.error}
            query={draft.slice(1)}
            rows={popRows}
            moreCount={kind === "slash" ? Math.max(0, m.total - popRows) : 0}
            listFocus={kind === "skills"}
            popRef={popRef}
            listRef={listRef}
            onPick={m.pick}
            onRetry={source.reload}
            onAllSkills={m.openAllSkills}
            onListKey={(event) => onKey(event, true)}
          />
        )}
        <textarea
          // Only Home's: the question dialog focuses this id, and others read a room.
          id={isHome ? INPUT_ID : undefined}
          ref={textareaRef}
          className={styles.box}
          rows={1}
          value={draft}
          readOnly={locked}
          aria-describedby={describedBy.join(" ") || undefined}
          onChange={(event) => m.onChange(event.target.value)}
          onKeyDown={(event) => onKey(event, false)}
          onBlur={() => target.stopped?.()}
          role="combobox"
          aria-autocomplete="list"
          aria-haspopup="listbox"
          aria-controls={popId}
          aria-expanded={isComboOpen}
          aria-activedescendant={
            isComboOpen && m.selected ? optionId(popId, m.selected) : undefined
          }
          placeholder={placeholder}
          title={hint}
          aria-label={`message to ${targetName}`}
          autoComplete="off"
          spellCheck={false}
        />
      </div>
      <span className={styles.sendRow}>
        {isWorking && (
          <span title={STOP_SEND_TITLE}>
            <Button
              onClick={() => void send(true)}
              quietReason={stopReason}
              offReason={offReason}
              awaitsInput
            >
              Stop &amp; send
            </Button>
          </span>
        )}
        {/* An empty box only waits for typing, so Send's border stays solid. */}
        <span title={isWorking ? queuedWords : undefined}>
          <Button
            primary
            hint="Enter"
            pending={pending}
            onClick={() => void send()}
            quietReason={sendReason}
            offReason={offReason}
            awaitsInput
          >
            Send
          </Button>
        </span>
      </span>
      {/* A locked box is silent otherwise. Always there in a room, so the change is announced. */}
      {!isHome && (
        <span id={statusId} role="status" className="sr-only">
          {locked ? SENDING_STATUS : ""}
        </span>
      )}
      {problem?.retry && (
        <SendFailure
          words={problem.words}
          offReason={offReason}
          onRetry={() => problem.retry && void deliver(problem.retry)}
        />
      )}
    </div>
  );
}
