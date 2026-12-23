// The Audio hub's DEVICES block (ds6 spec 1): the microphone and speaker picks, what each
// resolves to now, the Bluetooth hint, and Save devices / Discard with the result. The list
// is read on open and on Refresh devices only (useDevices); the picks save both setting ids
// through setup, so a refused value shows under its pick and keeps the draft. A failed read
// is this block's error alone: the state row and feed above it come from SSE and keep working.
import { useState } from "react";
import { formatClock } from "../../../../time";
import { Button, Mark } from "../../../../ui";
import { ListStateBlock } from "../../../frame";
import shared from "../../shared/hardware.module.css";
import { deviceOptions } from "./deviceWords";
import { DevicePick } from "./DevicePick";
import type { DevicesReport } from "./parseDevices";
import { useDevices } from "./useDevices";
import styles from "./devices.module.css";

const INPUT_ID = "audio.input_device";
const OUTPUT_ID = "audio.output_device";
const RESTART_CAPTION =
  "Voice reads its devices when it starts: Stop voice, then Start voice, to switch now.";
const BLUETOOTH_LINE =
  "Your headset shows only under other host APIs, so it's probably paired but not connected.";

type Drafts = Readonly<{ input?: string; output?: string }>;
type Result =
  | { kind: "saved" }
  | { kind: "failed"; words: string }
  | { kind: "refused"; errors: Readonly<Record<string, string>> };

/** The block's body once a report is in hand. */
function DevicePicks({
  report,
  save,
}: {
  report: DevicesReport;
  save: (
    values: Record<string, string>,
  ) => Promise<{ set: string[]; errors: Record<string, string> }>;
}) {
  const [drafts, setDrafts] = useState<Drafts>({});
  const [result, setResult] = useState<Result | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const input = drafts.input ?? report.input.spec;
  const output = drafts.output ?? report.output.spec;
  const isChanged = input !== report.input.spec || output !== report.output.spec;
  const errors = result?.kind === "refused" ? result.errors : {};

  const edit = (kind: "input" | "output", value: string) => {
    setDrafts((old) => ({ ...old, [kind]: value }));
    setResult(null);
  };
  const discard = () => {
    setDrafts({});
    setResult(null);
  };
  const run = async () => {
    setIsSaving(true);
    try {
      const reply = await save({ [INPUT_ID]: input, [OUTPUT_ID]: output });
      const refused = Object.keys(reply.errors).length > 0;
      setResult(refused ? { kind: "refused", errors: reply.errors } : { kind: "saved" });
      // A saved value now reads from the re-read list; a refused one keeps what was typed.
      if (!refused) setDrafts({});
    } catch (failure) {
      setResult({
        kind: "failed",
        words: failure instanceof Error ? failure.message : String(failure),
      });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <>
      <div className={styles.picks}>
        <DevicePick
          label="Microphone"
          options={deviceOptions(report, "input")}
          configured={report.input}
          value={input}
          onChange={(value) => edit("input", value)}
          refusal={errors[INPUT_ID] ?? ""}
        />
        <DevicePick
          label="Speaker or headset"
          options={deviceOptions(report, "output")}
          configured={report.output}
          value={output}
          onChange={(value) => edit("output", value)}
          refusal={errors[OUTPUT_ID] ?? ""}
        />
      </div>
      {report.bluetoothHint && <p className={styles.hint}>{BLUETOOTH_LINE}</p>}
      <div className={styles.foot}>
        <Button
          primary
          onClick={() => void run()}
          pending={isSaving}
          quietReason={isChanged ? undefined : "nothing changed"}
        >
          Save devices
        </Button>
        {isChanged && <Button onClick={discard}>Discard</Button>}
        <span className={styles.status} role="status">
          {result?.kind === "saved" && (
            <>
              <span className={shared.ok}>
                <Mark shape="check" /> Saved.
              </span>
              <span className={shared.caption}>{RESTART_CAPTION}</span>
            </>
          )}
          {result?.kind === "failed" && (
            <span className={shared.fail}>
              <Mark shape="cross" /> failed: {result.words}
            </span>
          )}
          {result?.kind === "refused" && (
            <span className={shared.fail}>
              <Mark shape="cross" /> failed: a value was refused
            </span>
          )}
        </span>
      </div>
    </>
  );
}

/** The DEVICES block. */
export function DevicesBlock() {
  const { part, readAt, isReading, refresh, save } = useDevices();
  let body;
  if (part === null) body = <ListStateBlock kind="loading" name="devices" />;
  else if (!part.ok) {
    body = (
      <ListStateBlock kind="error" name="Audio hub" error={part.error} onCheckAgain={refresh} />
    );
  } else body = <DevicePicks report={part.data} save={save} />;
  return (
    <section aria-labelledby="audiohub-devices-h">
      <div className={shared.subhead}>
        <h3 id="audiohub-devices-h" className="hud-label">
          Devices
        </h3>
        <span className={shared.subheadWords}>
          {isReading ? "reading…" : readAt !== null && `read ${formatClock(readAt)}`}
          <Button onClick={refresh} pending={isReading}>
            Refresh devices
          </Button>
        </span>
      </div>
      {body}
    </section>
  );
}
