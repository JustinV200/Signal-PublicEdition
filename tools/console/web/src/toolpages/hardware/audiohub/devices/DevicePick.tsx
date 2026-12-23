// One device pick (ds6 spec 1): its label, the shared Select, the flag
// (`default` while it is auto and unchanged, `edited` while it differs from the saved value),
// what it resolves to now, and the words of a refused value. Device names come from the
// tool, so every one renders as text.
import { useId } from "react";
import { Mark, Select } from "../../../../ui";
import shared from "../../shared/hardware.module.css";
import { AUTO_VALUE, nowWords } from "./deviceWords";
import type { DeviceOption } from "./deviceWords";
import type { Configured } from "./parseDevices";
import styles from "./devices.module.css";

interface DevicePickProps {
  label: string;
  options: readonly DeviceOption[];
  /** What the saved value resolves to now. */
  configured: Configured;
  /** The draft: the value in the select. */
  value: string;
  onChange: (value: string) => void;
  /** Why setup refused the draft; "" for none. */
  refusal: string;
}

/** The pick. */
export function DevicePick({
  label,
  options,
  configured,
  value,
  onChange,
  refusal,
}: DevicePickProps) {
  const id = useId();
  const now = nowWords(configured);
  const isEdited = value !== configured.spec;
  return (
    <div className={styles.pick}>
      <label htmlFor={id}>{label}</label>
      <span className={styles.selectRow}>
        <Select id={id} options={options} value={value} onChange={onChange} />
        {isEdited ? (
          <span className={styles.edited}>edited</span>
        ) : (
          value === AUTO_VALUE && <span className={styles.defaultFlag}>default</span>
        )}
      </span>
      <span className={styles.now}>
        {now.isError ? (
          <span className={shared.errLine}>
            <Mark shape="cross" /> {now.line}
          </span>
        ) : (
          <span>{now.line}</span>
        )}
        {now.fallback && <span>{now.fallback}</span>}
      </span>
      {refusal && <span className={shared.errLine}>{refusal}</span>}
    </div>
  );
}
