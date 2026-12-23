// Which relays this PC uses, with a way to the side Settings that change it.
import { useEffect, useRef } from "react";
import { look } from "../../../../../rooms";
import { Button } from "../../../../../ui";
import { useRoomsSettings } from "../../shared";
import { knownPart, NotKnown } from "../form";
import { RELAY_MODE_WORDS } from "../side/relayDraft";
import { RELAYS_ID, useRelaysSaves } from "../side/saved";

function toRelays(): void {
  const heading = document.getElementById(RELAYS_ID);
  heading?.scrollIntoView({ block: "nearest" });
  heading?.focus();
}

export function RelaysLine() {
  const view = useRoomsSettings();
  const saves = useRelaysSaves();
  const seen = useRef(saves);
  const { retry } = view;
  useEffect(() => {
    if (seen.current === saves) return;
    seen.current = saves;
    retry();
  }, [saves, retry]);
  const known = knownPart(view, (data) => data.relays.mode);
  if (known.kind !== "known") {
    return <NotKnown known={known} what="the relay settings" onRetry={retry} />;
  }
  return (
    <p className={look.line}>
      {RELAY_MODE_WORDS[known.value]} · for every room on this PC
      <Button onClick={toRelays}>Change</Button>
    </p>
  );
}
