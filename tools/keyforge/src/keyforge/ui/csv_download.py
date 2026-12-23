"""The Download CSV dialog: pick a path (default output/keystrokes.csv) and save there."""

from pathlib import Path
from tkinter import filedialog, messagebox

import pandas as pd

from keyforge.config import OUTPUT_DIR

DEFAULT_FILENAME = "keystrokes.csv"


def save_keystrokes_csv(keystrokes: pd.DataFrame) -> None:
    """Ask for a save path and write keystrokes there, reporting the result in a dialog.

    Args:
        keystrokes: The predict_keystrokes table.
    """
    path = filedialog.asksaveasfilename(
        initialdir=OUTPUT_DIR,
        initialfile=DEFAULT_FILENAME,
        defaultextension=".csv",
        filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
    )
    if not path:
        return
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        keystrokes.to_csv(path, index=False)
    except PermissionError:
        messagebox.showerror(
            "Save failed",
            f"Could not write to:\n{path}\n\n"
            "The file is open in another program (e.g. Excel). "
            "Close it and try again, or pick a different filename.",
        )
        return
    except OSError as error:
        messagebox.showerror("Save failed", f"Could not save CSV:\n{error}")
        return
    messagebox.showinfo("Saved", f"Saved to:\n{path}")
