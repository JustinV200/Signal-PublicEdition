// The Audio hub's Advanced block (ds6 spec 1): the console's hub log and the config path
// (with Copy), when the console last started the hub, and the models and music lines. No
// host, port or token. The data is the provider's `advanced` JSON, checked here.
import { useMemo } from "react";
import { isDict, stringOr } from "../../../api";
import { formatClock } from "../../../time";
import type { AdvancedData } from "../../frame";
import shared from "../shared/hardware.module.css";
import { PathRow } from "../shared/PathRow";

const MODELS_LINE = "Whisper (speech to text) · Kokoro (the voice) · downloaded on the first start";
const MUSIC_LINE =
  'ask Main ("pause the music"), or say it to Voice; no music controls on this page in M2';

interface Extra {
  hubLog: string;
  config: string;
  lastStart: string | null;
}

function parseExtra(raw: unknown): Extra | null {
  if (!isDict(raw)) return null;
  return {
    hubLog: stringOr(raw.hub_log, ""),
    config: stringOr(raw.config, ""),
    lastStart: stringOr(raw.last_start, null),
  };
}

/** The block. */
export function AudiohubAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseExtra(data.extra), [data.extra]);
  if (!extra) return <p className={shared.caption}>Reading…</p>;
  return (
    <div className={shared.advanced}>
      <dl className={shared.facts}>
        <PathRow label="Hub log" path={extra.hubLog} />
        <PathRow label="Config" path={extra.config} />
        <dt>Last start</dt>
        <dd>
          {extra.lastStart
            ? `${formatClock(extra.lastStart)} · by the console`
            : "not started by the console"}
        </dd>
        <dt>Models</dt>
        <dd>{MODELS_LINE}</dd>
        <dt>Music</dt>
        <dd>{MUSIC_LINE}</dd>
      </dl>
    </div>
  );
}
