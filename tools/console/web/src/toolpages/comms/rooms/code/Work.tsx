// Work in progress: what you sent, what others sent, and what their agents say they're doing.
// Secure rooms send none. Names, paths, refs and tasks are other people's words.
import type { CodePart, CodeWork, RoomHead } from "../../../../api/rooms";
import { look, NOT_BUILT_WORDS, SaidName, saidWhen } from "../../../../rooms";
import { CopyButton, visiblePath } from "../../../../ui";
import styles from "./code.module.css";

interface Named {
  repoName(repo: string): string;
  now: number;
}

function Mine({ rows, repoName, now }: Named & { rows: CodeWork["mine"] }) {
  return rows.map((row) => (
    <li key={`mine ${row.repo}`}>
      <span className={look.name}>You</span>
      <div className={look.meta}>
        <bdi>{repoName(row.repo)}</bdi>
        <span>{row.at === null ? "not sent yet" : `sent ${saidWhen(row.at, now)}`}</span>
        {row.nextAt !== null && <span>next {saidWhen(row.nextAt, now)}</span>}
        <span>files: {row.files}</span>
        {row.skipped !== null && <span>! Skipped: {visiblePath(row.skipped)}</span>}
      </div>
    </li>
  ));
}

function Peers({ rows, repoName, now }: Named & { rows: CodeWork["peers"] }) {
  return rows.map((row, at) => (
    <li key={`peer ${at}`}>
      <SaidName who={row.who} />
      <div className={look.meta}>
        <bdi>{repoName(row.repo)}</bdi>
        <span>{saidWhen(row.at, now)}</span>
        <span>files: {row.files}</span>
        <code>{visiblePath(row.ref)}</code>
        <CopyButton text={row.ref} label="Copy ref" />
      </div>
    </li>
  ));
}

function Intents({ rows, repoName, now }: Named & { rows: CodeWork["intents"] }) {
  return rows.map((row, at) => (
    <li key={`intent ${at}`}>
      <SaidName who={row.who} />
      <div className={look.meta}>
        <span>
          <bdi>{repoName(row.repo)}</bdi> (<code>{visiblePath(row.branch)}</code>)
        </span>
        <span>
          says: <bdi>{visiblePath(row.task)}</bdi>
        </span>
        {row.paths.length > 0 && <code>{row.paths.map(visiblePath).join(", ")}</code>}
        <span>since {saidWhen(row.since, now)}</span>
      </div>
    </li>
  ));
}

export function Work({ room, code, now }: { room: RoomHead; code: CodePart; now: number }) {
  if (room.mode === "secure") {
    return <p className={look.hint}>Secure rooms don&apos;t send work in progress.</p>;
  }
  const { work, repos } = code;
  const repoName = (id: string) => visiblePath(repos.find((repo) => repo.id === id)?.name ?? id);
  const named = { repoName, now };
  let body;
  if (code.unchecked.includes("work")) {
    body = <p className={look.line}>? Couldn&apos;t check work in progress.</p>;
  } else if (work === null) {
    body = <p className={look.hint}>{NOT_BUILT_WORDS}</p>;
  } else if (work.mine.length + work.peers.length + work.intents.length === 0) {
    body = <p className={look.hint}>None yet.</p>;
  } else {
    body = (
      <ul className={`${look.rows} ${styles.work}`}>
        <Mine rows={work.mine} {...named} />
        <Peers rows={work.peers} {...named} />
        <Intents rows={work.intents} {...named} />
      </ul>
    );
  }
  return (
    <>
      <p className={look.lead}>WORK IN PROGRESS</p>
      {body}
    </>
  );
}
