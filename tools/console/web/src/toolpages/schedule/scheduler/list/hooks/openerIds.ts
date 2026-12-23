// The ids of the spans around the buttons that open the form (`New`, a row's `Edit`), so focus
// can go back to the one that opened it when the form closes. The shared Button has no id.

/** The span around `New`. */
export const NEW_ID = "sched-new";

/** The span around the `Edit` button of the row with `rowKey`. */
export const editId = (rowKey: string): string => `sched-edit-${rowKey}`;
