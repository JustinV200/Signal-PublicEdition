// The console's state shapes (disc, ring, dashed ring, half, square, open square, diamond,
// triangle, cross, check, plus the Scheduler page's four source shapes: clock, bubble,
// hexagon, grid, and the lock of a private job) drawn as SVG in currentColor. As text, ● ○ ◐ ▸ ✗ ✓
// differ or fall back from font to font; drawn, they look the same everywhere. `Mark` sits inline in text. A shape is
// always a second cue: the words beside it carry the state, so marks are
// hidden from screen readers.
import styles from "./mark.module.css";

export type MarkShape =
  | "disc"
  | "ring"
  | "dashedRing"
  | "half"
  | "square"
  | "squareOpen"
  | "diamond"
  | "triangle"
  | "cross"
  | "check"
  | "clock"
  | "bubble"
  | "hexagon"
  | "grid"
  | "lock";

// Shapes are drawn on a box of BOX units centred on 0, sized to look alike.
const BOX = 11;
const DISC_R = 4.5;
const RING_R = 3.75;
const STROKE = 1.5;
const SQUARE_HALF = 4;
const DIAMOND_HALF = 5.2;
const CROSS_HALF = 3.5;
// ▸: points right, like the selected-row cursor it replaces.
const TRIANGLE_POINTS = "-3.5,-4.5 4.5,0 -3.5,4.5";
// ✓: a short stroke down, then a long one up to the right.
const CHECK_POINTS = "-4,0.5 -1.5,3.5 4.5,-3.5";
// The dashed ring (nothing here yet): its path counted as DASH_UNITS long, so
// "1 1" gives DASH_UNITS / 2 even dashes whatever the radius.
const DASH_UNITS = 16;
// clock: the ring plus an hour hand (up) and a minute hand (right).
const CLOCK_HANDS = "M0 0V-2.5M0 0H2";
// bubble: a rounded box with a tail at the bottom left.
const BUBBLE_HALF_W = 4.5;
const BUBBLE_TOP = -4;
const BUBBLE_BOTTOM = 2;
const BUBBLE_RADIUS = 1.5;
const BUBBLE_TAIL = "M-2.5 2L-3.5 4.5L0 2";
// hexagon: six points on a circle of this radius, flat sides left and right.
const HEXAGON_R = 4.5;
const HEXAGON_POINTS = Array.from({ length: 6 }, (_, i) => {
  const angle = (Math.PI / 3) * i + Math.PI / 6;
  return `${(HEXAGON_R * Math.cos(angle)).toFixed(2)},${(HEXAGON_R * Math.sin(angle)).toFixed(2)}`;
}).join(" ");
// grid: two by two small squares.
const GRID_CELL = 3.5;
const GRID_GAP = 1;
// lock: a filled body with a shackle above it.
const LOCK_SHACKLE = "M-2.25 -0.5V-2.25a2.25 2.25 0 0 1 4.5 0V-0.5";

/** The bare shape in BOX units around 0, coloured by `currentColor`. */
function ShapeBody({ shape }: { shape: MarkShape }) {
  const outline = { fill: "none", stroke: "currentColor", strokeWidth: STROKE };
  switch (shape) {
    case "disc":
      return <circle r={DISC_R} fill="currentColor" />;
    case "ring":
      return <circle r={RING_R} {...outline} />;
    case "dashedRing":
      return <circle r={RING_R} {...outline} pathLength={DASH_UNITS} strokeDasharray="1 1" />;
    case "half":
      // ◐: a ring with its left half filled.
      return (
        <>
          <circle r={RING_R} {...outline} />
          <path d={`M0 ${-RING_R} A${RING_R} ${RING_R} 0 0 0 0 ${RING_R} Z`} fill="currentColor" />
        </>
      );
    case "square":
      return (
        <rect
          x={-SQUARE_HALF}
          y={-SQUARE_HALF}
          width={SQUARE_HALF * 2}
          height={SQUARE_HALF * 2}
          fill="currentColor"
        />
      );
    case "squareOpen":
      // The square's outline, inset by half the stroke so it spans the same box as the filled one.
      return (
        <rect
          x={-(SQUARE_HALF - STROKE / 2)}
          y={-(SQUARE_HALF - STROKE / 2)}
          width={SQUARE_HALF * 2 - STROKE}
          height={SQUARE_HALF * 2 - STROKE}
          {...outline}
        />
      );
    case "diamond":
      return (
        <polygon
          points={`0,${-DIAMOND_HALF} ${DIAMOND_HALF},0 0,${DIAMOND_HALF} ${-DIAMOND_HALF},0`}
          fill="currentColor"
        />
      );
    case "triangle":
      return <polygon points={TRIANGLE_POINTS} fill="currentColor" />;
    case "cross":
      return (
        <path
          d={`M${-CROSS_HALF} ${-CROSS_HALF}L${CROSS_HALF} ${CROSS_HALF}M${CROSS_HALF} ${-CROSS_HALF}L${-CROSS_HALF} ${CROSS_HALF}`}
          {...outline}
          strokeLinecap="round"
        />
      );
    case "check":
      return (
        <polyline points={CHECK_POINTS} {...outline} strokeLinecap="round" strokeLinejoin="round" />
      );
    case "clock":
      return (
        <>
          <circle r={RING_R} {...outline} />
          <path d={CLOCK_HANDS} {...outline} strokeLinecap="round" />
        </>
      );
    case "bubble":
      return (
        <>
          <rect
            x={-BUBBLE_HALF_W}
            y={BUBBLE_TOP}
            width={BUBBLE_HALF_W * 2}
            height={BUBBLE_BOTTOM - BUBBLE_TOP}
            rx={BUBBLE_RADIUS}
            {...outline}
          />
          <path d={BUBBLE_TAIL} {...outline} strokeLinejoin="round" />
        </>
      );
    case "hexagon":
      return <polygon points={HEXAGON_POINTS} {...outline} strokeLinejoin="round" />;
    case "lock":
      return (
        <>
          <path d={LOCK_SHACKLE} {...outline} />
          <rect
            x={-SQUARE_HALF}
            y={-0.75}
            width={SQUARE_HALF * 2}
            height={5.5}
            fill="currentColor"
          />
        </>
      );
    case "grid":
      return (
        <>
          {[-1, 1].flatMap((row) =>
            [-1, 1].map((col) => (
              <rect
                key={`${row}${col}`}
                x={col < 0 ? -GRID_GAP / 2 - GRID_CELL : GRID_GAP / 2}
                y={row < 0 ? -GRID_GAP / 2 - GRID_CELL : GRID_GAP / 2}
                width={GRID_CELL}
                height={GRID_CELL}
                fill="currentColor"
              />
            )),
          )}
        </>
      );
  }
}

/** An inline mark, about the size of a lowercase letter, in the text's colour. */
export function Mark({ shape }: { shape: MarkShape }) {
  const half = BOX / 2;
  return (
    <svg
      className={styles.mark}
      viewBox={`${-half} ${-half} ${BOX} ${BOX}`}
      aria-hidden="true"
      focusable="false"
    >
      <ShapeBody shape={shape} />
    </svg>
  );
}
