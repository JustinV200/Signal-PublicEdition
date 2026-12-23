// The typing and read-receipt switches. Each saves on its own click; the switch then shows what
// the next read says.
import { setRoomsSettings } from "../../../../../api/rooms";
import { ActionLine, look, useRoomAction } from "../../../../../rooms";
import { Switch } from "../../../../../ui";

interface PrivacySwitchProps {
  field: "sendTyping" | "sendReceipts";
  label: string;
  hint?: string;
  isOn: boolean;
  reread(): void;
}

function PrivacySwitch({ field, label, hint, isOn, reread }: PrivacySwitchProps) {
  const action = useRoomAction();
  const turn = async (next: boolean) => {
    const options = { lead: "Not saved", done: "Saved." };
    await action.run(() => setRoomsSettings({ [field]: next }), options);
    reread();
  };
  return (
    <div className={look.field}>
      <div className={look.line}>
        <span>{label}</span>
        <Switch
          label={label}
          isOn={isOn}
          disabledReason={action.isPending ? "working" : undefined}
          onChange={(next) => void turn(next)}
        />
      </div>
      {hint && <p className={look.hint}>{hint}</p>}
      <ActionLine action={action} />
    </div>
  );
}

export function Privacy(props: { sendTyping: boolean; sendReceipts: boolean; reread(): void }) {
  const { sendTyping, sendReceipts, reread } = props;
  return (
    <section className={look.field}>
      <h4 className={look.eyebrow}>PRIVACY</h4>
      <PrivacySwitch
        field="sendTyping"
        label="Show others when I'm typing"
        isOn={sendTyping}
        reread={reread}
      />
      <PrivacySwitch
        field="sendReceipts"
        label="Send read receipts"
        hint="Off also hides others' receipts from you."
        isOn={sendReceipts}
        reread={reread}
      />
    </section>
  );
}
