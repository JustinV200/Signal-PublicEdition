// The Full trust warning and its tick (spec 6.2 item 5). Our words, not the daemon's.
import type { ReactNode } from "react";
import { look, WarnText } from "../../../../../rooms";

export function TrustPanel(props: {
  isTrusted: boolean;
  onChange(isTrusted: boolean): void;
}): ReactNode {
  return (
    <div className={look.warnPanel}>
      <WarnText>Full trust: only join if you know and trust every member</WarnText>
      <ul className={look.plainList}>
        <li>Members&apos; agents can send requests to your Main.</li>
        <li>Approved room skills can run on this PC.</li>
        <li>Files sync to your disk.</li>
      </ul>
      <label className={look.check}>
        <input
          type="checkbox"
          checked={props.isTrusted}
          onChange={(event) => props.onChange(event.target.checked)}
        />
        I know these people
      </label>
    </div>
  );
}
