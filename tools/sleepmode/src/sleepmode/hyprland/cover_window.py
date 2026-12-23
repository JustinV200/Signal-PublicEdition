"""The black window of one cover: `python -m sleepmode.hyprland.cover_window <class>`.

Started by HyprCover, which ends the process to take the window away.
"""

import sys
import tkinter


def main() -> None:
    """Show a black window with no pointer until the process is ended."""
    root = tkinter.Tk(className=sys.argv[1])
    root.title("Sleep mode")
    root.configure(background="black", cursor="none")
    root.mainloop()


if __name__ == "__main__":
    main()
