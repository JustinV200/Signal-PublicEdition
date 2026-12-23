// The setup wizard's Autostart section: each tool's scheduled task (at logon or
// on a schedule) from `setup autostart`, with its state in words and one
// button that turns it on or off through the same setup command. Off keeps
// the task and leaves a running process alone; On registers a missing task
// without starting it (the CLI's rules, tools/setup autostart/command.py).
import { firstJson, parseAutostart } from "../../../api";
import type { AutostartTask } from "../../../api";
import { Button, Mark } from "../../../ui";
import { HealthList } from "../health";
import { OutputLog, useSetupRun } from "../run";
import styles from "../setup.module.css";
import { useSetupQuery } from "../useSetupQuery";
import { autostartItem, toggleLabel } from "./autostartWords";

/** The section: a list of tasks, each with its On/Off button, and the last change's log. */
export function AutostartSection() {
  const query = useSetupQuery("autostart", { command: "autostart" }, (lines) =>
    parseAutostart(firstJson(lines)),
  );
  const toggle = useSetupRun();
  const tasks = query.data ?? [];
  const byKey = new Map(tasks.map((task) => [autostartItem(task).key, task]));

  const flip = async (task: AutostartTask) => {
    const state = task.state === "on" ? "off" : "on";
    await toggle.run({ command: "autostart", tool: task.tool, state }, task.tool);
    query.reload();
  };

  return (
    <section className={styles.screen}>
      <h2 className={styles.subhead}>Autostart</h2>
      <p className={styles.note}>
        What starts on its own, at logon or on a schedule. Off keeps the task and leaves anything
        running alone until it ends.
      </p>
      {query.error && (
        <p className={styles.problem}>
          <Mark shape="cross" /> {query.error}
        </p>
      )}
      {!query.data && !query.error && <p className={styles.note}>loading…</p>}
      {query.data && (
        <HealthList
          items={tasks.map(autostartItem)}
          renderAction={(item) => {
            const task = byKey.get(item.key);
            if (!task) return null;
            return (
              <Button {...toggle.button(task.tool)} onClick={() => void flip(task)}>
                {toggleLabel(task.state)}
              </Button>
            );
          }}
        />
      )}
      <OutputLog run={toggle} what="Autostart" />
    </section>
  );
}
