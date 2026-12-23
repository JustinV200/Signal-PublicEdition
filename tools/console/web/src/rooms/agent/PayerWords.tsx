// Whose PC runs an ask, by the daemon's own rules (agent/rules/payer.py): the console's words
// and the count first, then the people, key before name. Says it couldn't check rather than
// guess. Part of rooms/agent.
import { Fragment } from "react";
import type { ReactNode } from "react";
import type { Member, Payer, Person, RoomHead } from "../../api/rooms";
import { SaidName } from "../said";

/** Past this many people, only the count. */
const NAMED_MAX = 3;
const UNCHECKED = "? couldn't check who runs asks";

export interface PayerWordsProps {
  payer: Payer | null;
  /** Null until the member list is read. */
  members: readonly Member[] | null;
  kicked: readonly Person[];
  you: RoomHead["you"];
}

/** A key as a person: you, a member, or one who has left. */
function who(key: string, { members, kicked, you }: PayerWordsProps): ReactNode {
  if (key === you.key) return "you";
  const found = members?.find((member) => member.key === key);
  if (found) return <SaidName who={{ ...found, name: found.name ?? "" }} />;
  const gone = kicked.find((person) => person.key === key);
  return (
    <>
      {gone?.keyShort && (
        <>
          <code>{gone.keyShort}</code>{" "}
        </>
      )}
      a former member
    </>
  );
}

function listed(keys: readonly string[], props: PayerWordsProps): ReactNode {
  // Without the member list nobody can be named, and nobody is called gone.
  if (keys.length > NAMED_MAX || !props.members) return null;
  return keys.map((key, at) => (
    <Fragment key={key}>
      {at === 0 ? ": " : ", "}
      {who(key, props)}
    </Fragment>
  ));
}

function onPcs(keys: readonly string[], props: PayerWordsProps): ReactNode {
  if (keys.length === 0) return "Nobody can run asks under this room's payer setting";
  if (keys.length === 1 && keys[0] === props.you.key) return "Runs on your PC";
  return (
    <>
      Runs on {keys.length} {keys.length === 1 ? "member's PC" : "members' PCs"}
      {listed(keys, props)}
    </>
  );
}

/** Each asker's own PC, or another listed one's when the asker is left out. */
function onAskers(include: string[], exclude: string[], props: PayerWordsProps): ReactNode {
  if (include.length > 0) {
    const { members, you } = props;
    // As the daemon: only a current member can run one. Unread, every listed key is counted.
    const isHere = (key: string) =>
      !members || key === you.key || members.some((member) => member.key === key);
    return onPcs(
      include.filter((key) => !exclude.includes(key) && isHere(key)),
      props,
    );
  }
  if (exclude.length === 0) return "Runs on each asker's PC";
  return (
    <>
      Runs on each asker&apos;s PC, except {exclude.length}
      {listed(exclude, props)}
    </>
  );
}

export function PayerWords(props: PayerWordsProps): ReactNode {
  const { payer, members, you } = props;
  if (!payer) return UNCHECKED;
  if (payer.runsOn === "owner") {
    const owner =
      you.role === "owner" ? you.key : members?.find((member) => member.role === "owner")?.key;
    return owner ? onPcs([owner], props) : "Runs on the owner's PC";
  }
  if (payer.runsOn === "asker") return onAskers(payer.include, payer.exclude, props);
  const key = payer.member ?? "";
  const role = key === you.key ? you.role : members?.find((member) => member.key === key)?.role;
  if (role === "owner" || role === "manager") return onPcs([key], props);
  // Not read, so whether they still hold the role isn't known.
  if (key === you.key ? role === null : !members) return UNCHECKED;
  // A named member who lost the role or left: the daemon goes back to each asker, lists unused.
  return onAskers([], [], props);
}
