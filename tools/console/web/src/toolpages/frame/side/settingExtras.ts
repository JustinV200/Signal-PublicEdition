// What a page shows under one of its settings fields (the Audio hub's voice Preview button),
// handed from the frame to the form's fields through context so the two forms (the side
// column and More settings) show the same extras without each being told about them.
import { createContext } from "react";
import type { ComponentType } from "react";

/** Something a page shows under one of its settings fields; it gets the field's draft. */
export type SettingExtra = ComponentType<{ draft: string }>;

/** The extras of the page in the frame, by setting id; none by default. */
export const SettingExtrasContext = createContext<Readonly<Record<string, SettingExtra>>>({});
