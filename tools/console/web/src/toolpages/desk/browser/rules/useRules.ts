// The Browser rules editor's working state: the profile, what the tool says is in force, the draft
// the owner edits and the one write. Edits change only the draft; `save` sends a proposal to the
// tool and waits (up to about 2 minutes while the desktop dialog is up), then re-reads the rules.
// Nothing here writes without the tool's own checks and dialog.
import { useCallback, useEffect, useRef, useState } from "react";
import { readRules, saveRules } from "./model/rulesApi";
import { changeCount, isSameRules } from "./model/rulesModel";
import type { ProfileId, Rules, RulesRead } from "./model/rulesModel";

export interface RulesState {
  profile: ProfileId;
  /** Switches profile: drops the draft and re-reads that profile's file. */
  setProfile: (profile: ProfileId) => void;
  /** What the tool says is in force; null until the first read lands. */
  read: RulesRead | null;
  draft: Rules | null;
  setDraft: (rules: Rules) => void;
  isChanged: boolean;
  /** How many edits the draft holds over what is in force. */
  edits: number;
  discard: () => void;
  /** Sends `proposal` (default: the draft) to the tool; it asks on the desktop when it must. */
  save: (proposal?: Rules) => Promise<void>;
  isWaiting: boolean;
  /** Edits are off: the rules haven't been read yet, or a save is waiting on the dialog. */
  isLocked: boolean;
  /** The result line; "" before the first try. */
  result: string;
  /** The tool's refusal per rule key (snake_case), after a save it refused as invalid. */
  fieldErrors: Record<string, string>;
}

/**
 * The editor's state. `initial` is only the first paint (the page's 10 s snapshot can be older
 * than this editor's own last save), so it re-reads on mount and on each profile change, and
 * stays locked until that read lands.
 */
export function useRules(initial: RulesRead | null, onSaved: () => void): RulesState {
  const [profile, setProfileState] = useState<ProfileId>("desktop");
  const [read, setRead] = useState<RulesRead | null>(initial);
  const [draft, setDraftState] = useState<Rules | null>(initial?.rules ?? null);
  const [isReady, setIsReady] = useState(false);
  const [isWaiting, setIsWaiting] = useState(false);
  const [result, setResult] = useState("");
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const isLive = useRef(true);
  const readTicket = useRef(0);
  useEffect(() => {
    isLive.current = true;
    return () => {
      isLive.current = false;
    };
  }, []);

  // Re-reads `id`'s rules; a read overtaken by a newer one (a profile change) is dropped.
  const readLanded = useCallback((ticket: number, fresh: RulesRead, isKeepingDraft: boolean) => {
    if (!isLive.current || ticket !== readTicket.current) return;
    setRead(fresh);
    if (!isKeepingDraft) setDraftState(fresh.rules);
    setIsReady(true);
  }, []);
  const readFailed = useCallback((ticket: number, error: unknown) => {
    if (!isLive.current || ticket !== readTicket.current) return;
    const why = error instanceof Error ? error.message : String(error);
    setResult(`✗ Couldn't read the rules: ${why}`);
  }, []);
  const load = useCallback(
    async (id: ProfileId, isKeepingDraft: boolean) => {
      const ticket = ++readTicket.current;
      try {
        readLanded(ticket, await readRules(id), isKeepingDraft);
      } catch (error) {
        readFailed(ticket, error);
      }
    },
    [readLanded, readFailed],
  );

  // The first read: written out here (not `load`) so setState only runs in the promise callbacks.
  useEffect(() => {
    const ticket = ++readTicket.current;
    readRules("desktop").then(
      (fresh) => readLanded(ticket, fresh, false),
      (error: unknown) => readFailed(ticket, error),
    );
  }, [readLanded, readFailed]);

  const setProfile = useCallback(
    (id: ProfileId) => {
      setProfileState(id);
      setIsReady(false);
      setRead(null);
      setDraftState(null);
      setResult("");
      setFieldErrors({});
      void load(id, false);
    },
    [load],
  );

  const setDraft = useCallback((rules: Rules) => {
    setDraftState(rules);
    setResult("");
    setFieldErrors({});
  }, []);

  const save = useCallback(
    async (proposal?: Rules) => {
      const rules = proposal ?? draft;
      if (!rules || !read?.baseHash) return;
      setIsWaiting(true);
      setResult("");
      setFieldErrors({});
      const { outcome, reason } = await saveRules(profile, rules, read.baseHash);
      // A refused save keeps the draft (the owner's work) unless the read it rested on is stale.
      if (reason !== "invalid") await load(profile, !outcome.isSaved && reason !== "stale");
      if (!isLive.current) return;
      if (outcome.isSaved) onSaved();
      setResult(outcome.words);
      setFieldErrors(outcome.fieldErrors);
      setIsWaiting(false);
    },
    [draft, read, profile, load, onSaved],
  );

  const inForce = read?.rules ?? null;
  const isChanged = draft !== null && inForce !== null && !isSameRules(draft, inForce);
  return {
    profile,
    setProfile,
    read,
    draft,
    setDraft,
    isChanged,
    edits: draft && inForce ? changeCount(inForce, draft) : 0,
    discard: () => inForce && setDraft(inForce),
    save,
    isWaiting,
    isLocked: isWaiting || !isReady,
    result,
    fieldErrors,
  };
}
