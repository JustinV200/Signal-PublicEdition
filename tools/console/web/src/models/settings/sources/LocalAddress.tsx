// The local model server's address: "Change address" opens a field. Nothing is asked anywhere
// until "Check and save"; a quick choice only fills the field. A silent server can be saved
// with a second press, an address off this PC can't. Cancel or typing drops a running check.
import { useEffect, useId, useRef, useState } from "react";
import type { FormEvent } from "react";
import { checkLocal } from "../../../api";
import { Button } from "../../../ui";
import type { MarkShape } from "../../../ui";
import { Line } from "../Line";
import styles from "../settings.module.css";
import type { SaveChoice } from "../useChoices";
import { failureWords } from "../useSave";

export const QUICK_ADDRESSES: readonly [string, string][] = [
  ["LM Studio, 127.0.0.1:1234", "http://127.0.0.1:1234"],
  ["Ollama, 127.0.0.1:11434", "http://127.0.0.1:11434"],
];

interface Result {
  shape: MarkShape;
  words: string;
  /** The silent address "Save it anyway" would save. */
  anyway?: string;
}

interface LocalAddressProps {
  url: string;
  save: SaveChoice;
  /** Why the address can't be checked now. */
  offReason: string | null;
  onSaved: () => void;
}

export function LocalAddress({ url, save, offReason, onSaved }: LocalAddressProps) {
  const id = useId();
  const [draft, setDraft] = useState<string | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [isBusy, setIsBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const opener = useRef<HTMLSpanElement>(null);
  const wasOpen = useRef(false);
  // Counts the field's changes: a check answered for an older one is dropped.
  const version = useRef(0);
  const isOpen = draft !== null;

  useEffect(() => {
    if (isOpen) input.current?.focus();
    else if (wasOpen.current) opener.current?.querySelector("button")?.focus();
    wasOpen.current = isOpen;
  }, [isOpen]);

  const edit = (value: string | null) => {
    version.current += 1;
    setIsBusy(false);
    setDraft(value);
    setResult(null);
  };

  const saveAddress = async (address: string, said: string) => {
    await save("local_url", address);
    setResult({ shape: "check", words: said });
    onSaved();
  };

  const attempt = async (action: (isDropped: () => boolean) => Promise<void>) => {
    if (isBusy) return;
    setIsBusy(true);
    const asked = version.current;
    const isDropped = () => asked !== version.current;
    try {
      await action(isDropped);
    } catch (failure) {
      if (!isDropped())
        setResult({ shape: "cross", words: `Not saved. ${failureWords(failure)}.` });
    } finally {
      if (!isDropped()) setIsBusy(false);
    }
  };

  const check = (event?: FormEvent) => {
    event?.preventDefault();
    const address = (draft ?? "").trim();
    void attempt(async (isDropped) => {
      const { state, words } = await checkLocal(address);
      if (isDropped()) return;
      if (state === "answers") return saveAddress(address, `Saved. ${words}`);
      const anyway = state === "silent" ? address : undefined;
      setResult({ shape: "cross", words: `Not saved. ${words}`, anyway });
    });
  };

  if (draft === null) {
    return (
      <span ref={opener}>
        <Button disabledReason={offReason ?? undefined} onClick={() => edit(url)}>
          Change address
        </Button>
      </span>
    );
  }
  return (
    <form className={styles.address} onSubmit={check}>
      <label htmlFor={id}>Address</label>
      <input
        ref={input}
        id={id}
        className={styles.input}
        value={draft}
        spellCheck={false}
        autoComplete="off"
        onChange={(event) => edit(event.target.value)}
      />
      <Button primary pending={isBusy} disabledReason={offReason ?? undefined} onClick={check}>
        Check and save
      </Button>
      <Button onClick={() => edit(null)}>Cancel</Button>
      <div className={styles.quick} role="group" aria-label="Usual addresses">
        <span className={styles.hint}>Usual ones:</span>
        {QUICK_ADDRESSES.map(([name, address]) => (
          <Button
            key={address}
            onClick={() => {
              edit(address);
              input.current?.focus();
            }}
          >
            {name}
          </Button>
        ))}
      </div>
      {result && (
        <Line shape={result.shape} role={result.shape === "check" ? "status" : "alert"}>
          {result.words}
        </Line>
      )}
      {result?.anyway && (
        <Button
          onClick={() =>
            void attempt(() => saveAddress(result.anyway ?? "", "Saved, though nothing answered."))
          }
        >
          Save it anyway
        </Button>
      )}
    </form>
  );
}
