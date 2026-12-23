// The dock the question dialog sits in: reads the store, shows the first open
// question (or the strip while hidden) and keeps a live region that announces
// each arrival once. Every open question's dialog stays mounted, so picks
// survive when another takes its place. Mounted by QuestionCell in every shell.
import { useEffect, useLayoutEffect } from "react";
import { keepOnly } from "../kept";
import { findAgent, openQuestions, useStore } from "../state";
import { useTicker } from "../time";
import { QuestionDialog } from "./dialog/QuestionDialog";
import styles from "./questions.module.css";
import { QuestionStrip } from "./QuestionStrip";
import { isStripOnly } from "./sheetRule";
import type { SheetGuard } from "./swapGuard";
import { askerName } from "./words";

/** How often the time left and the 930 s hide are re-read. */
const TICK_MS = 15_000;

interface QuestionDockProps {
  placement: "desk" | "phone" | "inline";
  /** The cell's guard; the dock tells it which dialog is open. */
  guard: SheetGuard;
  /** Shows an agent's conversation; null is main. */
  onShowAgent: (agent: string | null) => void;
}

/** The dialog or strip for the first open question; nothing when none wait. */
export function QuestionDock({ placement, guard, onShowAgent }: QuestionDockProps) {
  const { state } = useStore();
  const isPhone = placement === "phone";
  const now = useTicker(TICK_MS);
  const { tree } = state.agents;
  const { isHidden, staleIds, shownIds, waiting } = state.questions;
  // Picks for a question that is answered or gone are dropped.
  useEffect(() => {
    keepOnly(
      "picks:",
      waiting.map((question) => question.id),
    );
  }, [waiting]);
  const open = openQuestions(state.questions, now);
  const first = open[0];
  // The last to arrive, which needn't be last in the order shown.
  const newest = [...state.questions.waiting].reverse().find((question) => open.includes(question));
  const isCollapsed = isStripOnly(first, { isPhone, isHidden, shownIds });
  const openId = (!isCollapsed && first?.id) || null;
  // A layout effect, so the guard is set before what was uncovered can be clicked.
  useLayoutEffect(() => guard.onSheet(openId), [guard, openId]);
  // The text changes on each arrival, so a screen reader says it once.
  const announcement = newest
    ? `Question from ${askerName(tree, newest)}${open.length > 1 ? ` (${open.length} waiting)` : ""}`
    : "";
  return (
    <>
      <p role="status" className="sr-only">
        {announcement}
      </p>
      {first && (
        <div
          className={
            isPhone
              ? [styles.sheet, isCollapsed && styles.collapsed].filter(Boolean).join(" ")
              : placement === "inline"
                ? styles.inline
                : styles.dock
          }
        >
          {isCollapsed && (
            <QuestionStrip
              questionId={first.id}
              count={open.length}
              askerName={askerName(tree, first)}
              isRoom={first.room !== null}
              isPhone={isPhone}
            />
          )}
          {open.map((question) => (
            <QuestionDialog
              key={question.id}
              question={question}
              total={open.length}
              isOpen={question === first && !isCollapsed}
              isGuarded={guard.isSwappedIn}
              isStale={staleIds.includes(question.id)}
              isPhone={isPhone}
              isInline={placement === "inline"}
              now={now}
              agentName={askerName(tree, question)}
              // Main's conversation is the null target.
              onShowAgent={() =>
                onShowAgent(
                  findAgent(tree, question.agent)?.role === "main" ? null : question.agent,
                )
              }
            />
          ))}
        </div>
      )}
    </>
  );
}
