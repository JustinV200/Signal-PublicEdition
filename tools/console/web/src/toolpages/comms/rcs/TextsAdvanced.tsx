// The Texts page's Advanced block (ds4 comms spec 4): the engine (its version) and store, the disk
// encryption word, the owner channel (only whether it is set, and how many texts wait on
// Main), whether agents may text others and the daemon log. Never a cookie, a session's
// content, the owner's number or a text. All text.
import { useMemo } from "react";
import type { AdvancedData } from "../../frame";
import { FactList, StateTag, styles } from "../shared";
import { parseTextsAdvanced } from "./parse";
import { updatesWords } from "./textsWords";

const BITLOCKER_WORDS: Record<string, string> = {
  off: "! Disk encryption off · the saved Google session isn't encrypted at rest",
  on: "on",
};

/** `✓ owner-only` or `✕ not owner-only: run rcs pair again`; `unconfirmed` when unknown. */
function StoreWords({ isOwnerOnly }: { isOwnerOnly: boolean | null }) {
  if (isOwnerOnly === null) return <>unconfirmed · </>;
  return isOwnerOnly ? (
    <StateTag shape="check" word="owner-only" />
  ) : (
    <StateTag shape="cross" word="not owner-only: run rcs pair again" />
  );
}

/** The block. */
export function TextsAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseTextsAdvanced(data.extra), [data.extra]);
  if (!extra) return <p className={styles.quiet}>Reading…</p>;
  const disk =
    extra.bitlocker === null
      ? "unconfirmed"
      : (BITLOCKER_WORDS[extra.bitlocker] ?? extra.bitlocker);
  return (
    <FactList
      facts={[
        {
          term: "Engine",
          value: `${extra.engine ? `${extra.engine} · ` : ""}hash checked on every run · `,
          copy: extra.enginePath,
        },
        {
          term: "Store",
          value: <StoreWords isOwnerOnly={extra.isStoreOwnerOnly} />,
          copy: extra.storePath,
        },
        { term: "Disk encryption", value: disk },
        {
          term: "Owner channel",
          value: extra.isOwnerChannelSet
            ? `set · your self-chat · hidden from agents · ${extra.waitingOnMain} texts waiting on Main's answer`
            : "not set: rcs owner set-channel <id>",
        },
        {
          term: "Texting others",
          value: extra.isTextingOthers ? "on (send.enabled)" : "off (send.enabled)",
        },
        { term: "Updates to you", value: updatesWords(extra.notify) },
        { term: "Daemon log", value: "", copy: extra.daemonLog },
      ]}
    />
  );
}
