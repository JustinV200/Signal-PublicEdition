// One linked repo: where it is, what of it is shared, and the ways to change that. Stop
// sharing and Unlink never ask the desktop and are greyed only while another answer is out;
// an unknown state claims nothing and still offers Stop.
import { useState } from "react";
import type { LinkedRepo } from "../../../../api/rooms";
import { ActionLine, look, plainName } from "../../../../rooms";
import { Button, visiblePath } from "../../../../ui";
import { AskFirst } from "../settings/form";
import { named, WAITING_WHY } from "../shares/named";
import { RulesForm, useHasRulesDraft } from "./RulesForm";
import { useRepoActions } from "./useRepoActions";

const STATE_WORDS = {
  true: "✓ Shared",
  false: "– Not shared",
  null: "? Couldn't check whether this is shared.",
};

/** The rules in words. Each entry is a path or pattern, so it is its own safe text. */
function Rules({ rules }: { rules: LinkedRepo["rules"] }) {
  const list = (items: string[] | null, all: string) =>
    items === null ? all : items.map(visiblePath).join(", ") || "none";
  const kept = [
    ...rules.exclude.map(visiblePath),
    ...rules.builtinExclude.map((item) => `${visiblePath(item)} (built in)`),
  ];
  return (
    <>
      <span>
        Branches: <bdi>{list(rules.branches, "Every branch")}</bdi>
      </span>
      <span>
        Folders: <bdi>{list(rules.folders, "The whole repo")}</bdi>
      </span>
      <span>
        Kept back: <bdi>{kept.join(", ") || "nothing"}</bdi>
      </span>
    </>
  );
}

export function RepoRow(props: { room: string; repo: LinkedRepo; blockedWhy: string | null }) {
  const { room, repo, blockedWhy } = props;
  const { give, take, shareAgain, stop, unlink } = useRepoActions(room, repo);
  const [isEditing, setIsEditing] = useState(false);
  const [isAsking, setIsAsking] = useState(false);
  const hasDraft = useHasRulesDraft(room, repo.id);
  const waitWhy = take.isPending ? WAITING_WHY : undefined;

  return (
    <li>
      <span className={look.name}>
        <bdi>{visiblePath(repo.name)}</bdi>
      </span>
      <div className={look.meta}>
        <span>{STATE_WORDS[`${repo.shared}`]}</span>
        {repo.remote && <code>{visiblePath(repo.remote)}</code>}
        <code>{visiblePath(repo.path)}</code>
        {repo.alsoLinkedBy !== null && repo.alsoLinkedBy.length > 0 && (
          <span>
            also linked by <bdi>{repo.alsoLinkedBy.map((name) => plainName(name)).join(", ")}</bdi>
          </span>
        )}
        <Rules rules={repo.rules} />
      </div>
      <div className={`${look.acts} ${look.under}`}>
        {repo.shared === true && (
          <Button onClick={() => setIsEditing(true)}>Change what&apos;s shared…</Button>
        )}
        {repo.shared !== false && (
          <Button
            offReason={waitWhy}
            onClick={() => {
              // An open Unlink question would have its yes ignored while Stop is out.
              setIsAsking(false);
              stop();
            }}
          >
            Stop sharing
          </Button>
        )}
        {repo.shared === false && (
          <Button offReason={blockedWhy ?? undefined} pending={give.isPending} onClick={shareAgain}>
            Share again…
          </Button>
        )}
        <Button offReason={waitWhy} onClick={() => setIsAsking(true)}>
          Unlink
        </Button>
        {waitWhy && <span className={look.reason}>{waitWhy}</span>}
      </div>
      <div className={look.flag}>
        {blockedWhy && repo.shared === false && <p className={look.reason}>{blockedWhy}</p>}
        {isAsking && (
          <AskFirst
            question={`Unlink ${plainName(repo.name)}? Your files stay. Work already sent stays with members.`}
            yes="Unlink"
            onYes={() => {
              setIsAsking(false);
              unlink();
            }}
            onNo={() => setIsAsking(false)}
          />
        )}
        {/* An edit stays on screen through a read that couldn't tell. */}
        {repo.shared !== false && (isEditing || hasDraft) && (
          <RulesForm
            room={room}
            repo={repo}
            blockedWhy={blockedWhy}
            onClose={() => setIsEditing(false)}
          />
        )}
        <ActionLine action={named(give, repo.name)} usesDialog />
        <ActionLine action={named(take, repo.name)} />
      </div>
    </li>
  );
}
