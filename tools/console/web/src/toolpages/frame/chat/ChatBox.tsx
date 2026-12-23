// The page's chat box (ds3 frame spec 3.8): a chip with the tool's name, a box that
// grows 1 to 4 rows, and Send. Enter sends, Shift+Enter breaks a line. What it
// sends reaches Main tagged with this page (the server adds the tag), and Main's
// reply opens above the box and is also in Home. With no running Main, Send is off
// with the reason in words and the draft is kept. A printable key typed outside a
// field focuses the box, except while the page shows its own box (an open room):
// then the chip says `Main` and the box takes only a click or Tab. After Send
// focus stays in the box. The draft is kept per tool while the window is open
// (the composer's box store), so leaving the page loses nothing typed.
import { useEffect, useImperativeHandle, useRef, useState, useSyncExternalStore } from "react";
import type { KeyboardEvent, Ref } from "react";
import { sendToolChat, UnauthorizedError } from "../../../api";
import { useAutoGrow } from "../../../input";
import { boxFor, sentPatch } from "../../../shell/home/composer";
import type { LocalMessage } from "../../../state";
import { useStore } from "../../../state";
import { Button, isStarterOnly, useIsNarrow } from "../../../ui";
import styles from "./chat.module.css";
import { repliesAfter, standInRow } from "./replyRows";
import { ReplyPanel } from "./ReplyPanel";
import { chatPlaceholder, isMainDown, sendLook, takesStrayKey } from "./sendLook";

const MAX_ROWS = 4;
/** Each tool's last fill, kept with its draft so a bare starter still can't be sent. */
const starters = new Map<string, string>();

/** What the page can do to the box from outside (the chamber's Ask Main). */
export interface ChatBoxHandle {
  /** Puts `text` in the box, focuses it and puts the caret at the end. */
  fill: (text: string) => void;
}

interface ChatBoxProps {
  tool: string;
  /** The tool's short name. */
  name: string;
  /** The page shows its own message box now, so this one must not be mistaken for it. */
  hasOwnBox?: boolean;
  ref?: Ref<ChatBoxHandle>;
}

/** The message sent from this page, until its panel is closed. */
interface SentMessage {
  id: string;
  text: string;
  at: number;
}

function inputTypeOf(element: Element | null): string | undefined {
  return element instanceof HTMLInputElement ? element.type : undefined;
}

/** The chat strip's content: reply panel, notes, and the form. */
export function ChatBox({ tool, name, hasOwnBox = false, ref }: ChatBoxProps) {
  const { state, dispatch } = useStore();
  const main = state.agents.tree?.main ?? null;
  const isDown = isMainDown(main);
  const box = boxFor(`chat:${tool}`);
  const { draft, pending: isSending } = useSyncExternalStore(box.subscribe, box.get, box.get);
  const setDraft = (text: string) => box.set({ draft: text });
  // What the last fill put in the box; a draft equal to it has no question yet.
  const [starter, setStarter] = useState(() => starters.get(tool) ?? null);
  const [sent, setSent] = useState<SentMessage | null>(null);
  const [failure, setFailure] = useState<{ text: string; words: string } | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const isNarrow = useIsNarrow();
  const placeholder = chatPlaceholder(name, isNarrow);
  useAutoGrow(textareaRef, draft, MAX_ROWS);

  useImperativeHandle(ref, () => ({
    fill: (text) => {
      setDraft(text);
      setStarter(text);
      starters.set(tool, text);
      const field = textareaRef.current;
      field?.focus();
      field?.setSelectionRange(text.length, text.length);
    },
  }));

  useEffect(() => {
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      const active = document.activeElement;
      if (takesStrayKey(hasOwnBox, event, active?.tagName, inputTypeOf(active)))
        textareaRef.current?.focus();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [hasOwnBox]);

  const look = sendLook(main, draft, starter);
  const send = async (text: string) => {
    if (!text || isDown) return;
    box.set({ pending: true });
    setFailure(null);
    try {
      const { id } = await sendToolChat(tool, text);
      setSent({ id, text, at: Date.now() });
      // Not words typed meanwhile, or ones a Retry didn't send.
      box.set(sentPatch(box.get(), text));
    } catch (error) {
      if (error instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      else setFailure({ text, words: error instanceof Error ? error.message : String(error) });
    } finally {
      box.set({ pending: false });
      textareaRef.current?.focus();
    }
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key !== "Enter" || event.shiftKey) return;
    event.preventDefault();
    if (isStarterOnly(draft, starter)) return;
    void send(draft.trim());
  };

  const message = sent ? state.messages.find((row) => row.id === sent.id) : undefined;
  // Until the page's own row arrives, a stand-in still sending holds its place.
  const question: LocalMessage | undefined = sent ? (message ?? standInRow(sent)) : undefined;
  const replies = sent ? repliesAfter(state.messages, sent.id, main?.id ?? null) : [];
  const deliveryFailed = message?.delivery === "failed" ? (message.error ?? "not delivered") : null;
  const failed =
    failure ?? (deliveryFailed && sent ? { text: sent.text, words: deliveryFailed } : null);
  return (
    <div className={styles.chat}>
      {sent && question && !deliveryFailed && (
        <ReplyPanel
          name={name}
          question={question}
          replies={replies}
          sentAt={sent.at}
          onClose={() => setSent(null)}
          onOpenHome={() => {
            dispatch({ type: "target", agent: null });
            dispatch({ type: "view", view: "home" });
          }}
        />
      )}
      <form className={styles.box} onSubmit={(event) => event.preventDefault()}>
        <span className={styles.chip}>{hasOwnBox ? "Main" : name}</span>
        <textarea
          ref={textareaRef}
          className={styles.textarea}
          rows={1}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={onKeyDown}
          placeholder={placeholder}
          aria-label={`Ask Main about ${name}`}
          autoComplete="off"
          spellCheck={false}
        />
        <span className={styles.sendWrap}>
          <Button
            primary
            hint={isNarrow ? undefined : "Enter"}
            onClick={() => (isStarterOnly(draft, starter) ? undefined : void send(draft.trim()))}
            pending={isSending}
            disabledReason={look.disabledReason}
            quietReason={look.quietReason}
            awaitsInput={look.awaitsInput}
          >
            Send
          </Button>
        </span>
      </form>
      {failed && (
        <p className={`${styles.caption} ${styles.failed}`}>
          failed: {failed.words}
          <Button onClick={() => void send(failed.text)}>Retry</Button>
        </p>
      )}
    </div>
  );
}
