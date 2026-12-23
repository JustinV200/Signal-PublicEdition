// The new code in full, with Copy, until Done.
import type { NewCode } from "../../../../../api/rooms";
import { look } from "../../../../../rooms";
import { Button, CopyButton } from "../../../../../ui";

export function NewCodePanel({ made, onDone }: { made: NewCode; onDone(): void }) {
  return (
    <div className={look.card}>
      <p className={look.bigCode}>{made.code}</p>
      <CopyButton text={made.code} />
      <p>
        Give it to the person by a way you trust. Anyone with it can ask to join until it expires;
        every member still votes. It shows in full only now.
      </p>
      <div className={look.buttons}>
        <Button onClick={onDone}>Done</Button>
      </div>
    </div>
  );
}
