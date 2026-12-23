// Reads the needs-info questions (GET /api/tools/jobhunt/questions) on mount and runs the two
// writes, answer and skip. Each write replaces the view with the reply, shows one result line and
// asks Home to re-read (so its wait drops). A write resolves to what the card shows: ok, a
// conflict with profile.md's old line, or the refusal's words. Nothing here throws.
import { useCallback, useEffect, useRef, useState } from "react";
import { getToolJson, postToolAction, RequestError } from "../../../../api";
import { refreshNeedsYou, useResultLine } from "../../../../needsyou";
import { parseConflict, parseQuestions } from "./parseQuestions";
import type { AppRef, QuestionsRead } from "./parseQuestions";
import { answerResultWords, skipResultWords } from "./questionsWords";

const PATH = "/api/tools/jobhunt/questions";
const UNREADABLE = "the questions came back in a shape this page can't read";
const HOME_LAG = " · Home may show it until its next check";

/** What a write did, for the card that sent it. */
export type WriteOutcome =
  | { kind: "ok" }
  | { kind: "conflict"; old: string; next: string }
  | { kind: "error"; words: string };

export interface QuestionsState {
  read: QuestionsRead | null;
  /** Words for a failed read; null when the last read worked. */
  error: string | null;
  result: ReturnType<typeof useResultLine>["result"];
  reload: () => void;
  answer: (id: string, value: string, replace: boolean) => Promise<WriteOutcome>;
  skip: (app: AppRef) => Promise<WriteOutcome>;
}

/** The questions and the writes. */
export function useQuestions(): QuestionsState {
  const [read, setRead] = useState<QuestionsRead | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { result, show } = useResultLine();
  const isLive = useRef(true);

  const take = useCallback((data: unknown): QuestionsRead | null => {
    const parsed = parseQuestions(data);
    if (isLive.current) {
      setError(parsed ? null : UNREADABLE);
      if (parsed) setRead(parsed);
    }
    return parsed;
  }, []);

  const reload = useCallback(() => {
    getToolJson(PATH).then(take, (failure: unknown) => {
      if (isLive.current) setError(failure instanceof Error ? failure.message : String(failure));
    });
  }, [take]);

  useEffect(() => {
    isLive.current = true;
    reload();
    return () => {
      isLive.current = false;
    };
  }, [reload]);

  /** Posts a write; the reply becomes the view, and `words` (from the new read) the result line. */
  const write = useCallback(
    async (
      path: string,
      body: unknown,
      words: (next: QuestionsRead) => string,
    ): Promise<WriteOutcome> => {
      try {
        const next = take(await postToolAction(`${PATH}/${path}`, body));
        if (!next?.available) return { kind: "error", words: UNREADABLE };
        const lag = next.warnings.length > 0 ? HOME_LAG : "";
        show({ shape: "check", text: words(next) + lag });
        refreshNeedsYou();
        return { kind: "ok" };
      } catch (failure) {
        return failureOutcome(failure);
      }
    },
    [show, take],
  );

  const answer = useCallback(
    (id: string, value: string, replace: boolean) =>
      write("answer", { id, value, replace }, (next) =>
        next.available ? answerResultWords(next.result, value, next.view).text : "",
      ),
    [write],
  );

  const skip = useCallback(
    (app: AppRef) => write("skip", { url: app.url }, () => skipResultWords(app).text),
    [write],
  );

  return { read, error, result, reload, answer, skip };
}

/** A conflict (409 with the two lines) or the server's words. */
function failureOutcome(failure: unknown): WriteOutcome {
  if (failure instanceof RequestError) {
    const conflict = parseConflict(failure.body);
    if (conflict) return { kind: "conflict", old: conflict.old, next: conflict.new };
  }
  return { kind: "error", words: failure instanceof Error ? failure.message : String(failure) };
}
