// The theme switcher and the High contrast switch (plan D14): Settings >
// Appearance on the desktop, the Look block on the phone. One radio per
// theme the glob in styles/themes finds (never a fixed list), the one in use
// marked "in use" in words, and the High contrast switch. A pick restyles
// the page at once and is saved (chooseLook); a failed save shows the saved
// look again and says why on the line under it. It starts on the saved look
// (useSwitcherLook).
import { useState } from "react";
import { UnauthorizedError } from "../api";
import type { Appearance } from "../api";
import { useStore } from "../state";
import { THEMES, themeLabel } from "../styles/themes";
import { Mark, Switch } from "../ui";
import { shownLook } from "./applyLook";
import { chooseLook } from "./chooseLook";
import styles from "./look.module.css";
import { themeWords } from "./themeSchemes";
import { useSwitcherLook } from "./useSwitcherLook";

const CONTRAST_HINT =
  "Stronger contrast, thicker borders and wider focus rings, on top of any theme.";

/** The theme radios, the High contrast switch and the save's outcome. */
export function LookSwitcher() {
  const { state, dispatch } = useStore();
  const [look, setLook] = useSwitcherLook(state.server?.appearance ?? null);
  const [isSaving, setIsSaving] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const pick = async (change: Partial<Appearance>) => {
    const next = { ...look, ...change };
    setIsSaving(true);
    setProblem(null);
    setLook(next);
    try {
      setLook(await chooseLook(next, look));
    } catch (failure) {
      if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      setLook(shownLook());
      setProblem(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className={styles.switcher}>
      {/* One save at a time (the controls are off meanwhile), so a failed one can't undo a later pick. */}
      <fieldset className={styles.themes} disabled={isSaving}>
        <legend className={styles.label}>Theme</legend>
        {THEMES.map((slug) => (
          <label key={slug} className={styles.theme}>
            <input
              type="radio"
              name="look-theme"
              value={slug}
              checked={look.theme === slug}
              onChange={() => void pick({ theme: slug })}
            />
            <span className={styles.themeName}>{themeWords(slug, themeLabel(slug))}</span>
            {look.theme === slug && <span className={styles.inUse}>in use</span>}
          </label>
        ))}
      </fieldset>
      <div className={styles.contrast}>
        <span className={styles.label}>High contrast</span>
        <Switch
          label="High contrast"
          isOn={look.highContrast}
          onChange={(isOn) => void pick({ highContrast: isOn })}
          disabledReason={isSaving ? "Saving…" : undefined}
        />
        <span className={styles.hint}>{CONTRAST_HINT}</span>
      </div>
      <p className={styles.outcome} role="status">
        {isSaving && "Saving…"}
        {problem && (
          <>
            <Mark shape="cross" /> Not saved, so the saved look is back: {problem}
          </>
        )}
      </p>
    </div>
  );
}
