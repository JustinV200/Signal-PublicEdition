// One conversation (ds4 comms spec 4, decision 1): `unread` or `read` with its mark, the
// name, when the last text came, and for an unread one `Ask Main`. gmcli keeps unread as a
// flag per conversation, so there is no count. Names and numbers are other people's data
// and render as text; no message body is ever on this page.
import type { ListState } from "../../frame";
import { AskMain, StateTag, styles as common, whenShort } from "../shared";
import { conversationName, textsAskText } from "./textsWords";
import type { Conversation } from "./parse";

/** The row for `conversation`. */
export function ConversationRow({
  conversation,
  now,
  state,
}: {
  conversation: Conversation;
  now: number;
  state: ListState;
}) {
  const name = conversationName(conversation);
  const last = conversation.lastMessageTime ? whenShort(conversation.lastMessageTime, now) : "";
  return (
    <li className={common.row}>
      <div className={common.line1}>
        <StateTag
          shape={conversation.isUnread ? "disc" : "ring"}
          word={conversation.isUnread ? "unread" : "read"}
          isStrong
        />
        <span>
          <span className={common.name}>{name}</span>{" "}
          {last && <span className={common.quiet}>last {last}</span>}
        </span>
        <span className={conversation.isUnread ? common.count : `${common.count} ${common.none}`}>
          {conversation.isUnread ? "unread" : "read"}
        </span>
        {conversation.isUnread && (
          <span className={common.acts}>
            <AskMain state={state} text={textsAskText(conversation)} />
          </span>
        )}
      </div>
    </li>
  );
}
