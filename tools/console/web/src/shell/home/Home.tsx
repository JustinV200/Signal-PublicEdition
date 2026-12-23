// Home (ds1 4): only the chat and the agent tree (spec 7.5). The tree on the
// left; on the right the conversation sheet, three rows: the agent's head
// (Clear, or Start / Restart), one body and the composer. The body scrolls and
// holds the pinned stack (every waiting approval whichever agent is shown, then
// the oldest open question, then Needs you, the brief's open waits, in flow, so none covers
// another) above the log. Needs you shows open in Main's view only; for a manager or
// subagent it folds to its head line, so the conversation keeps its height. A send scrolls
// both the body and the log (a scroller inside it) to their end. Opening a subagent from the tree
// swaps the head, the log and the composer for its read-only transcript (`transcript/`); the
// composer stays mounted, hidden, so a draft in it survives.
// Home fills `main` and scrolls inside itself; under 860px the tree stacks
// above the sheet in a quarter of the height (30% under 720px).
import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { AgentHead, ApprovalList } from "../../agents";
import { focusInput } from "../../input";
import { NeedsYouSection } from "../../needsyou";
import { QuestionCell } from "../../questions";
import { targetAgent, useStore } from "../../state";
import { Composer } from "./composer";
import styles from "./home.module.css";
import { HomeLog } from "./HomeLog";
import { resolveOpenSub } from "./transcript/openSub";
import type { OpenSub } from "./transcript/openSub";
import { GoneHead, ReadOnlyFoot, SubagentHead, TranscriptBody } from "./transcript/SubagentSheet";
import { HomeTree } from "./tree/HomeTree";
import { useRevealOnSend } from "./useRevealOnSend";

/** The Home page. */
export function Home() {
  const { state, dispatch } = useStore();
  const bodyRef = useRef<HTMLDivElement>(null);
  useRevealOnSend(bodyRef, state.messages);
  const shown = targetAgent(state.agents);
  // Brief waits are the owner's inbox that Main relays: open there, folded elsewhere.
  const isMainShown = (shown?.role ?? "main") === "main";

  // The open transcript, and where focus goes when it closes: the composer, or the subagent's
  // row in the tree (the effect runs once the sheet shows the chat again).
  const [openSub, setOpenSub] = useState<OpenSub | null>(null);
  const returnFocus = useRef<{ to: "composer" | "row"; subId: string } | null>(null);
  const open = openSub && resolveOpenSub(state.agents.tree, openSub);
  const closeSub = (to: "composer" | "row") => {
    if (openSub) returnFocus.current = { to, subId: openSub.subId };
    setOpenSub(null);
  };
  useEffect(() => {
    const back = returnFocus.current;
    if (openSub || !back) return;
    returnFocus.current = null;
    if (back.to === "composer") focusInput();
    else document.querySelector<HTMLElement>(`[data-sub-id="${CSS.escape(back.subId)}"]`)?.focus();
  }, [openSub]);
  // A desktop shell's `show` turns the page to an agent's chat: leave any open transcript.
  const showTick = useRef(state.showTick);
  useEffect(() => {
    if (showTick.current === state.showTick) return;
    showTick.current = state.showTick;
    setOpenSub(null);
  }, [state.showTick]);
  const target = (agent: string | null) => dispatch({ type: "target", agent });
  const showAgent = (agent: string | null) => {
    target(agent);
    closeSub("composer");
  };
  const onSheetKey = (event: KeyboardEvent) => {
    if (!openSub || event.key !== "Escape" || event.defaultPrevented) return;
    // Handled here: the shell's window Esc key would otherwise focus the composer.
    event.stopPropagation();
    event.nativeEvent.stopPropagation();
    closeSub("row");
  };
  const managerId = open && open.manager.role !== "main" ? open.manager.id : null;
  return (
    <div className={`frame ${styles.home}`}>
      <HomeTree
        onOpenSubagent={(agentId, sub) => setOpenSub({ agentId, subId: sub.id })}
        openSubagentId={openSub?.subId ?? null}
        onShowAgent={() => closeSub("composer")}
      />
      {/* Esc closes the transcript; the keys inside it are plain buttons, a scroller and details. */}
      <section className={styles.sheet} aria-label="Conversation" onKeyDown={onSheetKey}>
        {open ? (
          <SubagentHead
            key={`${open.manager.id}/${open.sub.id}`}
            manager={open.manager}
            sub={open.sub}
            onBack={() => {
              target(managerId);
              closeSub("row");
            }}
          />
        ) : openSub ? (
          <GoneHead />
        ) : (
          <AgentHead />
        )}
        {/* What waits on you (approval cards, then the question) above the log. */}
        <div ref={bodyRef} className={styles.body}>
          <QuestionCell dock="inline" className={styles.pinned} onShowAgent={showAgent}>
            {/* Each card is its own `Approval needed` region. */}
            <ApprovalList />
          </QuestionCell>
          {/* The key resets the fold for each agent shown. */}
          <NeedsYouSection
            key={isMainShown ? "main" : shown?.id}
            isFolded={!isMainShown}
            className={styles.needs}
          />
          {openSub ? (
            <TranscriptBody open={open} onBackToMain={() => showAgent(null)} />
          ) : (
            <HomeLog />
          )}
        </div>
        <div className={styles.composerSlot} hidden={Boolean(open)}>
          <Composer />
        </div>
        {open && <ReadOnlyFoot manager={open.manager} onMessage={() => showAgent(managerId)} />}
      </section>
    </div>
  );
}
