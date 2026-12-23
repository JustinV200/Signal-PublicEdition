"""Model-facing text for the whiteboard MCP server: instructions and drawing tool descriptions.

A calling model sees only these strings, so each says what the tool does,
the coordinate space, the black-background rule, and where to put things.
Kept apart from the registration code so wording can be tuned in one place.
The view tools' text (to-do, night, idle, task grid) is in view_descriptions.py.
"""

COORDINATES = (
    "Coordinates are board pixels: origin at the top-left, x to the right, y down, the same "
    "space as board_look images, so a point in a board_look image is the same point here. "
    "Without a board fit that's the projector's 1280x720 pixels; once a fit exists (after "
    "board_calibrate or board_fit) it's the logical board space, whose width and height "
    "board_look reports (from the daemon's /api/status)."
)

BLACK_BACKGROUND = (
    "The projected page is black, and black is no light, so everything drawn shows as light "
    "on the board. Use bright, high-contrast colours (white, yellow, cyan #00e5ff, lime, "
    "magenta) and thin strokes. Never fill large areas: that washes out the owner's dark "
    "marker ink."
)

PLACEMENT = (
    "Put additions in empty space next to the owner's drawings, close to what they refer "
    "to, unless the owner asks you to overlay or mark up their work."
)

# Lessons from the real board (a header cut off, colour-only status, a ghosted saved board).
# Every session carries the server instructions, so these stay short.
SAFE_AREA = (
    "Read the board size from board_look before laying anything out, and keep a margin of "
    "about 30 px inside it: the physical board's frame can still hide a strip along an edge, so "
    "check that headers, keys and the ends of long lines show."
)
NOT_COLOUR_ALONE = (
    "Never let colour alone carry meaning: pair it with a word, a symbol or a status number, "
    "and draw a key saying what each number means. Use white for dense text."
)
LIVE_DATA = (
    "Draw live data (tasks, to-dos, status) fresh from the current data, and never show a "
    "save's old text as current. To use a save as a template, board_load it with "
    "include_ink=false, board_remove any saved-ink-* item, then redraw every data item."
)
GRIDS = (
    "In a grid of items, give each item its own box, order them by % done (most done first) "
    "and put grouped queued and done boxes in the last slots; past 7 items add a column "
    "rather than shrinking the text."
)
CHECK_AFTER = (
    "After drawing, call board_look(clean=false) and fix any overlap, wrapping or cut-off text."
)
LAYOUTS = (
    "A save whose description starts with 'Layout:' is a reusable layout: fill it in as a "
    "template, as its description says. To design a new one with the owner, use the "
    "whiteboard-design skill."
)

SERVER_INSTRUCTIONS = (
    "whiteboard drives the owner's projector whiteboard: a projector shines onto a physical "
    "whiteboard and a webcam watches it. board_look shows you the board; board_draw and the "
    "other board_* tools project diagrams, text and annotations onto it. board_save and "
    "board_load keep whole boards to pull up again later. board_todo_show switches the board to "
    "the owner's TODO list (from life/) and board_todo_hide switches back. While sleep mode's "
    "night view shows, drawings stay hidden until it ends and anything that would flash the "
    "board is refused. "
    f"{COORDINATES} {BLACK_BACKGROUND} {PLACEMENT} {SAFE_AREA} {NOT_COLOUR_ALONE} "
    f"{LIVE_DATA} {GRIDS} {CHECK_AFTER} {LAYOUTS} The first call starts the whiteboard "
    "daemon (and the projector page) if it isn't running."
)

BOARD_LOOK = f"""See the physical whiteboard: returns a photo of it as an image, plus its size and \
the items currently projected.

The photo is warped into board coordinates, so it lines up exactly with board_draw. {COORDINATES}

Args:
    clean: True (default) briefly blanks the projection while the photo is taken, so it shows
        only the owner's ink. False keeps your projected items visible, e.g. to check how a
        drawing landed. Check every drawing this way before you finish.
    raw: True skips the board fit and returns the camera view rectified to the full projector
        area (1280x720), so you can see where the physical board's corners are and pass them
        to board_fit(quad=...). Without calibration the raw camera frame is returned instead.

Returns the image and a line with its pixel size, the coordinate space and the item list."""

BOARD_DRAW = f"""Project an item onto the whiteboard in the box (x, y, w, h). Returns its id.

{COORDINATES}
{BLACK_BACKGROUND}
{PLACEMENT}

Args:
    kind: What content is:
        "text": plain text; the font auto-fits the box unless style.font_size is set.
        "markdown": Markdown (headings, lists, bold), rendered and sanitized.
        "math": a KaTeX/LaTeX expression, e.g. \\int_0^1 x^2\\,dx
        "mermaid": Mermaid source (flowchart, sequence, ...), rendered in a dark theme.
        "svg": SVG markup, scaled into the box. Scripts, event handlers, foreignObject,
            <style> elements and external links are stripped, so colour shapes with
            presentation attributes (fill, stroke) or style="": a shape styled only by a
            stylesheet falls back to a black fill, which is invisible on the board.
        "rough": a JSON list of hand-drawn shapes in box-local pixels ((0,0) is the box's
            top-left): {{"shape": "rect"|"ellipse", "x", "y", "w", "h"}},
            {{"shape": "line"|"arrow", "x1", "y1", "x2", "y2"}},
            {{"shape": "path", "d": "<svg path data>"}};
            each may add "color" and "stroke_width". Good for circling, underlining, arrows
            pointing at the owner's ink.
        "image": a PNG/JPEG under tools/whiteboard/.state/, as a repo-relative path with
            forward slashes, e.g. tools/whiteboard/.state/snapshots/<file>.png.
    content: The content for that kind.
    x, y, w, h: The box in board pixels.
    id: Reuse an existing id to replace that item; empty creates a new one.
    style: Optional {{"color": "#rrggbb", "stroke_width": px, "font_size": px (0 = auto),
        "rough": bool (hand-drawn wobble, default true), "opacity": 0-1}}."""

BOARD_MOVE = f"""Move or resize a projected item to the box (x, y, w, h).

{COORDINATES} Returns a confirmation."""

BOARD_REMOVE = """Remove one projected item by id (ids come from board_draw or board_list)."""

BOARD_CLEAR = """Remove every projected item, leaving the board black (the owner's ink stays).

Only use this when asked to clear the board; prefer board_remove for your own items."""

BOARD_PLACEHOLDER = f"""Move the dashed "Claude is thinking" box to where you plan to draw.

While you work, the daemon shows that box beside the owner's change. Call this first, with the \
area your answer will fill, so the owner sees where it's coming. The box disappears on its own \
when you draw. Does nothing if no box is showing. {COORDINATES}

Args:
    x, y, w, h: The box in board pixels."""

BOARD_LIST = (
    """List the items currently projected: id, kind, box (x, y, w, h), content and style."""
)

BOARD_HIGHLIGHT = f"""Flash a bright box on the board for a few seconds to point at something.

Use it to show the owner which part of their drawing you mean. {COORDINATES}

Args:
    x, y, w, h: The box to flash, in board pixels.
    seconds: How long it stays (default 3)."""

BOARD_CALIBRATE = """Calibrate the camera to the projector, then fit the projection to the board.

Projects ArUco markers, finds them in the camera image and stores the camera-to-projector
mapping; then takes a blank photo, finds the physical whiteboard's outline and warps the
projection onto it. Run it after the camera or projector moves. Fails clearly if the camera
can't see the projected markers (it needs aiming at the board). Returns the reprojection
error and whether the board outline was found."""

BOARD_FIT = """Fit the projection to the physical whiteboard's outline (or show/clear the fit).

Args:
    mode: "auto" (default) re-detects the board outline with the camera. "show" projects the
        current outline so the owner can check it. "clear" removes the fit, back to the full
        1280x720 projector area.
    quad: Manual override when auto-detection fails: the board's four corners in projector
        pixels, clockwise from the top-left, as [x1, y1, x2, y2, x3, y3, x4, y4]. Read them off
        a board_look(raw=True) image. Giving quad ignores mode.

Returns what was done and the resulting board coordinate size."""

BOARD_REALIGN = """Re-align the projection to the board now: the markers flash for about a second,
the camera-to-projector mapping is solved again, and if the projector, camera or board moved, the
fit follows (your items stay on the same spot of the board). If nothing moved, nothing changes.

Use it when the owner says your drawings look off, misplaced or shifted, or asks to re-align.
Returns {ok, changed, message} plus the measured distances (camera px): projector_drift_px,
camera_shift_px, before_px and after_px, and reprojection_error_px."""

BOARD_SAVE = """Save the whole whiteboard under a name, to pull it up again later with board_load.

Keeps a copy of your projected items and, when the camera is calibrated, a clean photo of the
owner's ink plus that ink extracted as bright strokes, so loading it projects their old drawing
back onto the board. Without calibration only the projected items are saved, and the result's
note says so.

Args:
    name: What to call it, e.g. "Q3 roadmap". Stored as a slug (lowercase a-z, 0-9, '-').
    description: One line about what's on the board, so board_saves can find it later. Write
        one whenever you can. For a reusable layout, start it with "Layout:" and say what each
        item id holds and how to fill it (the whiteboard-design skill's format).
    overwrite: Replace an existing save with the same name. Without it, a taken name fails.
    refresher: Leave it out unless the board is drawn from live data: "tasks" for a task grid
        (board_tasks_show redraws it) or "todo" for the to-do list. The Signal console then
        shows an Update button for this save.

Returns the save's name, slug, item count, whether ink was kept, and a note if scene-only."""

BOARD_LOAD = """Bring a saved whiteboard back: its projected items, plus the owner's saved ink
projected as bright strokes covering the board.

When the owner asks to pull up, open or show an old board or diagram, call board_saves first to
find it by name or description, then load it by name.

Args:
    name: The save's name or slug, as board_saves lists it.
    mode: "replace" (default) clears your current items first; "overlay" adds the saved ones on
        top (items with the same id replace the current ones).
    include_ink: Project the owner's saved strokes too (default true). Pass false for a layout or
        any board you'll fill with fresh data, then board_remove its saved-ink-* item if one shows.

Items are scaled to the current board if its size changed since the save. Returns what was
restored."""

BOARD_SAVES = """List saved whiteboards, newest first: name, slug, description, created date (UTC),
item count and whether the owner's ink was saved.

Use board_saves to find a board by its description when the owner asks to pull up an old
diagram, then pass its name to board_load."""

BOARD_DELETE_SAVE = """Delete one saved whiteboard by name or slug.

Only when the owner asks; it can't be undone. What's projected now stays as it is."""
