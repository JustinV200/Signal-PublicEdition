// Join with a code (spec 6.1). The typed code outlives each attempt's form.
import { useState } from "react";
import type { ReactNode } from "react";
import { look } from "../../../../../rooms";
import type { PlaceProps } from "../../nav";
import { CodeForm } from "./CodeForm";

export function JoinPane({ refreshList }: PlaceProps<"join">): ReactNode {
  const [attempt, setAttempt] = useState(0);
  return (
    <div className={look.form}>
      <h3 tabIndex={-1}>Join with a code</h3>
      <CodeForm
        key={attempt}
        refreshList={refreshList}
        onCancelCheck={() => setAttempt((count) => count + 1)}
      />
    </div>
  );
}
