// The Edit button every source has. Its span's id is where focus returns when the form closes.
import { Button } from "../../../../../ui";
import type { ScheduleRow } from "../../data/types";
import { editId } from "../hooks/openerIds";
import styles from "../list.module.css";

interface EditButtonProps {
  row: ScheduleRow;
  /** Why Edit is off, in words; undefined when it's on. */
  reason: string | undefined;
  onEdit: () => void;
}

/** Edit, disabled with `reason` as its tooltip. */
export function EditButton({ row, reason, onEdit }: EditButtonProps) {
  return (
    <span id={editId(row.key)} className={styles.opener}>
      <Button quietReason={reason} onClick={onEdit}>
        Edit
      </Button>
    </span>
  );
}
