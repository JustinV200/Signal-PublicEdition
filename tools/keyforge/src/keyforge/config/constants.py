"""Model hyperparameters, output bounds and UI/replay defaults, unchanged from KeyForge's config.py.

These must match how the checkpoint was trained, so they're constants, not settings.
"""

# --- Model ---------------------------------------------------------------
BASE_MODEL = "microsoft/deberta-v3-base"
NUM_CONTINUOUS = 3
MAX_TOKEN_LENGTH = 512

# --- Output / physical bounds (match training preprocessing) -------------
# (min, max) clamp in ms for each continuous feature, in output order.
FEATURE_BOUNDS = {
    "DwellTime": (0.0, 300.0),
    "FlightTime": (0.0, 900.0),
    "typing_speed": (0.0, 490.0),
}

FEATURE_COLUMNS = ["char", "prev_char", "DwellTime", "FlightTime", "typing_speed"]

# --- UI / replay ---------------------------------------------------------
WINDOW_TITLE = "KeyForge"
WINDOW_SIZE = "420x460"

# Average typist speed; replay is scaled relative to this baseline.
BASELINE_WPM = 40.0
WPM_MIN = 20
WPM_MAX = 200
COUNTDOWN_SECONDS = 3
