// Settings > Skills (ds2 2, 3, 5): the header with its counts and buttons, the Import and
// Make panels, the list (Making, Not approved, Skills) and the review screen. This holds
// which of them shows; the data is in `useSkillsData`, the rules in the list, panels and
// review folders.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { discardImport, openReview, stopMaking } from "../../../api";
import type { Review } from "../../../api";
import { useStore } from "../../../state";
import { Button, Mark } from "../../../ui";
import { Section } from "../../../settingskit";
import { ImportPanel, MakePanel, ReviewScreen, useImport, useMake } from "../../../skills";
import { SkillsList } from "./list/SkillsList";
import { hasSkillCreator, headerWords, makingRows, skillGroups } from "./list/listModel";
import { nextSentPending } from "./sentLine";
import styles from "./skills.module.css";
import { useSkillsData } from "./useSkillsData";

const NEEDS_SKILL_CREATOR =
  "needs the skill-creator skill, which isn't installed: Import it first.";
const SENT_WORDS = "Sent to Main. It shows here as Making once a manager takes it.";

type Panel = "none" | "import" | "make";
type Screen = { kind: "list" } | { kind: "review"; review: Review; isRenamed: boolean };

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

/** The whole section; `onDone` runs after an install, to hand focus back to the section. */
export function SkillsSection({ onDone }: { onDone: () => void }) {
  const data = useSkillsData();
  const { state, dispatch } = useStore();
  const [panel, setPanel] = useState<Panel>("none");
  const [screen, setScreen] = useState<Screen>({ kind: "list" });
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState("");
  // The "Sent to Main" line: on from Start until the first Making row (see sentLine.ts).
  const [sentPending, setSentPending] = useState(false);
  const [stoppingId, setStoppingId] = useState<string | null>(null);

  const making = makingRows(state.agents.tree);
  const catalog = data.catalog ?? [];
  const pending = data.pending ?? [];

  // A scratch manager came or went: its draft (if any) is now a Not approved row.
  const makingIds = making.map((row) => row.id).join(",");
  const lastIds = useRef(makingIds);
  const { reloadPending } = data;
  useEffect(() => {
    // A Making row appeared: the manager took it, so the line is done for good.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSentPending((isPending) => nextSentPending(isPending, { kind: "making", makingIds }));
    if (lastIds.current === makingIds) return;
    lastIds.current = makingIds;
    reloadPending();
  }, [makingIds, reloadPending]);

  const showReview = async (name: string, isRenamed: boolean) => {
    setNotice("");
    try {
      const result = await openReview(name);
      if (result.kind === "refused") return setNotice(`✗ ${result.reason}`);
      setScreen({ kind: "review", review: result.review, isRenamed });
      setPanel("none");
    } catch (failure) {
      setNotice(`✗ ${messageOf(failure)}`);
    }
  };
  const backToList = () => {
    setScreen({ kind: "list" });
    data.reload();
  };
  const remove = async (name: string) => {
    setNotice("");
    try {
      await discardImport(name);
      if (screen.kind === "review") setScreen({ kind: "list" });
      data.reload();
    } catch (failure) {
      setNotice(`✗ ${messageOf(failure)}`);
    }
  };
  const stop = async (id: string) => {
    setNotice("");
    setStoppingId(id);
    try {
      await stopMaking(id);
    } catch (failure) {
      setNotice(`✗ ${messageOf(failure)}`);
    } finally {
      setStoppingId(null);
    }
  };
  const openHome = (id: string) => {
    dispatch({ type: "target", agent: id });
    dispatch({ type: "view", view: "home" });
  };

  const imp = useImport((name, isRenamed) => void showReview(name, isRenamed));
  const make = useMake(() => {
    setSentPending((isPending) => nextSentPending(isPending, { kind: "started" }));
    setPanel("none");
  });
  const toggle = (which: Exclude<Panel, "none">) => setPanel(panel === which ? "none" : which);

  const isReviewing = screen.kind === "review";
  // An agent's question stays the strip during a review, so no click meant for the bar can
  // answer it. A layout effect, so the dialog is never painted first; `Show` still opens it.
  const waitingIds = state.questions.waiting.map((question) => question.id).join(",");
  useLayoutEffect(() => {
    if (isReviewing && waitingIds) dispatch({ type: "questionsHidden", isHidden: true });
  }, [isReviewing, waitingIds, dispatch]);

  const creatorOff =
    data.catalog && !hasSkillCreator(data.catalog) ? NEEDS_SKILL_CREATOR : undefined;
  const meta = data.error ? (
    <span className={styles.errWord}>
      <Mark shape="cross" /> Couldn&apos;t read your skills: {data.error}
    </span>
  ) : (
    <span className={styles.meta} role="status">
      {isReviewing ? `reviewing ${screen.review.name}` : headerWords({ ...data, making })}
    </span>
  );
  const actions = isReviewing ? undefined : (
    <>
      {data.error && <Button onClick={data.reload}>Try again</Button>}
      <Button expanded={panel === "import"} onClick={() => toggle("import")}>
        Import
      </Button>
      <Button
        expanded={panel === "make"}
        disabledReason={creatorOff}
        onClick={() => toggle("make")}
      >
        Make one with Claude
      </Button>
    </>
  );

  return (
    <Section title="Skills" meta={meta} actions={actions}>
      {screen.kind === "review" ? (
        <ReviewScreen
          key={screen.review.name}
          review={screen.review}
          isRenamed={screen.isRenamed}
          onBack={backToList}
          onRemove={(name) => void remove(name)}
          onInstalled={() => {
            backToList();
            onDone();
          }}
        />
      ) : (
        <>
          {panel === "import" && (
            <ImportPanel imp={imp} catalog={catalog} onCancel={() => setPanel("none")} />
          )}
          {panel === "make" && <MakePanel make={make} onCancel={() => setPanel("none")} />}
          {notice && (
            <p className={styles.errWord} role="alert">
              {notice}
            </p>
          )}
          {sentPending && (
            <p className={styles.sent} role="status">
              {SENT_WORDS}
            </p>
          )}
          {data.catalog && data.pending && (
            <SkillsList
              groups={skillGroups({ catalog, pending, making, query })}
              catalog={catalog}
              totalPending={pending.length + making.length}
              query={query}
              stoppingId={stoppingId}
              onQuery={setQuery}
              onReview={(name) => void showReview(name, false)}
              onRemove={(name) => void remove(name)}
              onOpenHome={openHome}
              onStop={(id) => void stop(id)}
            />
          )}
        </>
      )}
    </Section>
  );
}
