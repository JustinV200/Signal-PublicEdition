// Sleep now asks first and posts the wake time only after Yes; Wake never asks. The page runs
// without a DOM here, so this renders the pure form (`SleepNowForm`) in each state and checks
// the args the container sends (`sleepOnArgs`).
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";
import { SleepNowForm } from "../../../../src/toolpages/hardware/sleepmode/SleepControls";
import { sleepOnArgs } from "../../../../src/toolpages/hardware/sleepmode/sleepWords";

const form = (asking: string | null, wakeText = "07:00") =>
  renderToStaticMarkup(
    <SleepNowForm
      wakeText={wakeText}
      onWakeText={vi.fn()}
      asking={asking}
      isPending={false}
      onSubmit={vi.fn()}
      onYes={vi.fn()}
      onNo={vi.fn()}
    />,
  );

it("Sleep now asks first, naming the wake time, and sends it only as a trimmed arg", () => {
  const idle = form(null);
  expect(idle).toContain("Sleep now");
  expect(idle).toContain('type="time"');
  expect(idle).not.toContain("inputMode");
  expect(idle).not.toContain("Turn sleep mode on");

  const asking = form("07:00");
  expect(asking).toContain("Turn sleep mode on until 07:00?");
  expect(asking).not.toContain("wake at");

  expect(form("")).toContain("Turn sleep mode on? Every screen");
  expect(sleepOnArgs("07:00")).toEqual({ wakeAt: "07:00" });
  expect(sleepOnArgs("")).toBeUndefined();
});
