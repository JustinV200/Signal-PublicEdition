// The recovery code step: after making a room, and for a new owner (spec 5).
import type { ReactNode } from "react";
import { look, plainName } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";
import { closePlace } from "../nav";
import type { PlaceProps } from "../nav";
import { SaveCode } from "./SaveCode";
import { useShownCode } from "./useShownCode";
import type { CodeView } from "./useShownCode";

const close = (
  <div className={look.buttons}>
    <Button onClick={closePlace}>Close</Button>
  </div>
);

/** Everything but the code itself. */
export function NoCode(props: { view: Exclude<CodeView, { kind: "code" }>; onRetry(): void }) {
  const { view, onRetry } = props;
  if (view.kind === "reading") {
    return (
      <p className={look.line} role="status">
        <Mark shape="half" /> Reading the code…
      </p>
    );
  }
  if (view.kind === "failed") {
    return (
      <>
        <p className={look.line} role="alert">
          <span className={look.error}>
            <Mark shape="cross" /> Couldn&apos;t check for a recovery code: {view.why}
          </span>
        </p>
        <div className={look.buttons}>
          <Button onClick={onRetry}>Try again</Button>
          <Button onClick={closePlace}>Close</Button>
        </div>
      </>
    );
  }
  return (
    <>
      <p className={look.lead}>
        <Mark shape="square" /> No recovery code is waiting.
      </p>
      <p className={look.hint}>
        If you haven&apos;t saved one, you can still end this room, but you can&apos;t leave it,
        step down, hand it over or replace a stolen key. If the room is new, end it and make
        another.
      </p>
      {close}
    </>
  );
}

export function RecoveryPane({ place, refreshList }: PlaceProps<"recovery">): ReactNode {
  const { view, retry } = useShownCode(place.room, place.name);
  return (
    <div className={look.form}>
      <h3 tabIndex={-1}>
        {view.kind === "code" ? "Save your recovery code" : "Recovery code"} for{" "}
        {plainName(place.name)}
      </h3>
      {view.kind === "code" ? (
        <SaveCode
          key={view.shown.code}
          room={place.room}
          shown={view.shown}
          refreshList={refreshList}
        />
      ) : (
        <NoCode view={view} onRetry={retry} />
      )}
    </div>
  );
}
