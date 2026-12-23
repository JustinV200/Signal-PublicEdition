"""Company job board scan (Linux side of scan-boards.ps1) and the patterns both use."""

from jobhunt_tool.boards.scan import scan_boards
from jobhunt_tool.boards.search_plan import make_plan

__all__ = ["make_plan", "scan_boards"]
