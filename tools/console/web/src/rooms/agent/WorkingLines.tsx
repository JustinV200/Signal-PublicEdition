// The asks running now, at the end of the thread: the state first, then who, key before name.
// Also what is said aloud when an ask's state changes; the lines themselves aren't live regions.
// Part of rooms/agent.
import { useEffect, useRef, useState } from "react";
import type { NamedKey, WorkingAsk } from "../../api/rooms";
import look from "../look/look.module.css";
import { SaidName } from "../said";
import { personWords } from "../thread/rows/personWords";
import { Mark } from "../../ui";

/** The console's words, then at most one person. */
interface Words {
  lead: string;
  who: NamedKey | null;
}

/** What an ask's state reads as; `second` is the line under it, or null. */
function wordsOf(ask: WorkingAsk, you: string): { first: Words; second: Words | null } {
  const { state, mine, asker, runner } = ask;
  const theirs = (lead: string, yours: string): Words =>
    mine ? { lead: yours, who: null } : { lead, who: asker };
  switch (state) {
    case "working":
      return { first: theirs("Working for", "Working for you"), second: null };
    case "waiting":
      return {
        first: theirs("Waiting for its turn: the ask from", "Waiting for its turn: your ask"),
        second: null,
      };
    case "asking":
      return {
        first: theirs("Waiting for an answer from", "Waiting for your answer"),
        second: null,
      };
    case "unanswered":
      return {
        first:
          runner.key === you
            ? { lead: "No answer from your PC", who: null }
            : { lead: "No answer from the PC of", who: runner },
        second: theirs("asked by", "asked by you. You can ask again."),
      };
  }
}

function Person({ words }: { words: Words }) {
  return (
    <>
      {words.lead}
      {words.who && (
        <>
          {" "}
          <SaidName who={words.who} />
        </>
      )}
    </>
  );
}

function StateMark({ state }: { state: WorkingAsk["state"] }) {
  if (state === "unanswered") return <span aria-hidden="true">!</span>;
  return <Mark shape={state === "working" ? "triangle" : "half"} />;
}

export function WorkingLines({ asks, you }: { asks: readonly WorkingAsk[]; you: string }) {
  return (
    <>
      {asks.map((ask) => {
        const { first, second } = wordsOf(ask, you);
        return (
          <div key={ask.ask} className={look.hint}>
            <div>
              <StateMark state={ask.state} /> <Person words={first} />
              {ask.state === "working" && (
                <span className="anim-pulse" aria-hidden="true">
                  {" "}
                  ●
                </span>
              )}
            </div>
            {second && (
              <div>
                <Person words={second} />
              </div>
            )}
          </div>
        );
      })}
    </>
  );
}

const plain = ({ lead, who }: Words) => (who ? `${lead} ${personWords(who)}` : lead);

/** The words for a `role="status"`: each ask that is new or whose state changed, once. */
export function useWorkingSaid(asks: readonly WorkingAsk[], you: string): string {
  const [said, setSaid] = useState("");
  const states = useRef(new Map<string, WorkingAsk["state"]>());
  useEffect(() => {
    const news = asks.filter((ask) => states.current.get(ask.ask) !== ask.state);
    states.current = new Map(asks.map((ask) => [ask.ask, ask.state]));
    if (news.length > 0) setSaid(news.map((ask) => plain(wordsOf(ask, you).first)).join(". "));
  }, [asks, you]);
  return said;
}
