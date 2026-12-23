// The new shell's tour bar (ds1 2, ds3 3.9), in the band under the header like
// Help: walks Home, the first tool tab and Settings (tourStops), opening each
// and saying what it is for. Started from Help's Take the tour at the last
// stop it reached (tourMemory); End tour keeps that stop, Finish forgets it.
// A tab click that isn't a stop says so, and Back returns to the last stop. It
// hides while Help is open and comes back when Help closes.
import { useEffect } from "react";
import { useStore } from "../../state";
import { Button, Mark } from "../../ui";
import { pageNameOf } from "../tabs/ShellTabs";
import { saveTourStop } from "./tourMemory";
import { stopActions, tourPosition } from "./tourStops";
import styles from "./tour.module.css";
import { useShellTourStops } from "./useShellTourStops";

/** What the bar says on a page that isn't a stop; `next` null at the last stop. */
function offTourNote(open: string, back: string, next: string | null): string {
  const onward = next ? `Next goes on to ${next}` : "Finish ends the tour";
  return `${open} isn't a stop on the tour. Back returns to ${back}; ${onward}.`;
}

/** The bar; renders nothing unless a tour is running and Help is closed. */
export function ShellTourBar() {
  const { state, dispatch } = useStore();
  const stops = useShellTourStops();
  const isShowing = state.tourStop !== null && !state.helpOpen;
  const { at, isOnStop } = tourPosition(
    stops,
    { view: state.view, toolPage: state.toolPage },
    state.tourStop ?? "home",
  );
  const here = stops[at];

  useEffect(() => {
    if (isShowing) saveTourStop(here.key);
  }, [isShowing, here.key]);

  if (!isShowing) return null;
  const isLast = at >= stops.length - 1;
  const go = (index: number) => stopActions(stops[index]).forEach(dispatch);
  const endTour = () => dispatch({ type: "tour", stop: null });
  const finish = () => {
    saveTourStop(null);
    endTour();
  };
  const openName =
    state.view === "tool"
      ? (pageNameOf(state.toolPage ?? "") ?? state.toolPage ?? "")
      : state.view === "system" || state.view === "setup"
        ? "Settings"
        : "Home";
  const next = isLast ? null : stops[at + 1].name;
  return (
    <section className="frame anim-fade" aria-label="console tour" role="status">
      <div className={`panel ${styles.tour}`}>
        <div className={`${styles.head} ${styles.tourHead}`}>
          <span className="hud-label">
            {isOnStop ? `Tour ${at + 1}/${stops.length} · ${here.name}` : `Tour · ${openName}`}
          </span>
          <span className={styles.tourButtons}>
            {/* A quiet reason: a caption would push Next along at the first stop. */}
            <Button
              onClick={() => go(isOnStop ? at - 1 : at)}
              quietReason={isOnStop && at === 0 ? "first stop" : undefined}
            >
              Back
            </Button>
            <Button primary onClick={() => (isLast ? finish() : go(at + 1))}>
              {isLast ? "Finish" : "Next"}
            </Button>
            <Button onClick={endTour}>End tour</Button>
          </span>
        </div>
        <p className={`${styles.note} ${styles.tourNote}`}>
          <Mark shape="triangle" />{" "}
          {isOnStop
            ? `The ${here.name} tab, marked tour above: ${here.text}`
            : offTourNote(openName, here.name, next)}
        </p>
      </div>
    </section>
  );
}
