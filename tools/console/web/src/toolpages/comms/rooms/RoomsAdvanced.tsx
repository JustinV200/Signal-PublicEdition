// The Rooms page's Advanced block (spec 2): your key, this node, the rooms folder, the live
// links and the notification line. All text.
import { useMemo } from "react";
import { parseRoomsAdvanced } from "../../../api/rooms";
import type { RoomLink } from "../../../api/rooms";
import { isDict } from "../../../api/toolpages";
import { plainName } from "../../../rooms";
import { visiblePath } from "../../../ui";
import type { AdvancedData } from "../../frame";
import { FactList, styles as comms } from "../shared";
import { NotifyLine } from "./notify";
import styles from "./rooms.module.css";

/** `Sam · direct · 18 ms`; `Sam · online` when the path or time isn't known. */
function linkWords({ name, path, relay, rttMs }: RoomLink): string {
  if (path === null || rttMs === null) return `${plainName(name)} · online`;
  // The relay is an address, not a name: every character shows, hidden ones spelled out.
  const via = path === "relay" && relay ? `relay (${visiblePath(relay)})` : path;
  return `${plainName(name)} · ${via} · ${rttMs} ms`;
}

/** Unchecked, an empty or short list doesn't mean nobody is online. */
function Links({ links, isUnchecked }: { links: readonly RoomLink[]; isUnchecked: boolean }) {
  if (links.length === 0 && !isUnchecked) return <>no live links</>;
  return (
    <ul className={styles.links}>
      {links.map((link, index) => (
        // Names can repeat and the list is replaced whole.
        <li key={index}>{linkWords(link)}</li>
      ))}
      {isUnchecked && <li className={styles.unsure}>Couldn&apos;t check the links.</li>}
    </ul>
  );
}

export function RoomsAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(
    () => (isDict(data.extra) ? parseRoomsAdvanced(data.extra) : null),
    [data.extra],
  );
  if (!extra) return <p className={comms.quiet}>Reading…</p>;
  // Unchecked, no folder doesn't mean "no one folder".
  const noFolder = extra.unchecked.includes("roomsFolder") ? (
    <span className={styles.unsure}>Couldn&apos;t check the rooms folder.</span>
  ) : (
    "not known yet"
  );
  return (
    <FactList
      facts={[
        { term: "Your key", value: "", copy: extra.keyFull.replaceAll("-", " ") },
        { term: "Node id", value: "", copy: extra.nodeId },
        {
          term: "Rooms folder",
          value: extra.roomsFolder === null ? noFolder : "",
          copy: extra.roomsFolder ?? undefined,
        },
        {
          term: "Links",
          value: <Links links={extra.links} isUnchecked={extra.unchecked.includes("links")} />,
        },
        { term: "Desktop notifications", value: <NotifyLine /> },
      ]}
    />
  );
}
