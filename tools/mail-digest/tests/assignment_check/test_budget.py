"""assignment_check.writer.budget: the writer never gets more than 4 line changes a check."""

from mail_digest.assignment_check.findings import Item
from mail_digest.assignment_check.writer import open_lines, select_items

PLAN = """# Week plan

## Overdue
- [ ] [hist-205] Practice Quiz (was due 2026-10-15 17:00)
- [ ] [chem-120] A58 (was due 2026-10-16; TODO: verify it was handed in)

## CHEM 120
- [ ] [chem-120] A54 (TODO: verify it was handed in)
- [ ] [chem-120] A55 (TODO: verify it was handed in)
- [ ] [chem-120] A58 handed in?
- [ ] [chem-120] A59 Recursion Drill (due 2026-10-19 23:59)
- [x] [chem-120] A48 (turned in per Classroom 2026-10-20) (site)
"""


def _item(name, course="chem-120", status="open", overdue=False):
    return Item(course, "classroom", name, "assignment", "", status, "https://x", overdue)


def test_changes_stay_within_the_budget_and_the_rest_wait():
    items = (
        _item("A48 Pipes", status="done"),  # already ticked: nothing to do
        _item("A54 Linked Lists", status="done"),  # 1 line
        _item("A55 Stacks", status="done"),  # 1 line
        _item("A58 Sorting", status="done"),  # 2 lines (Overdue and the section)
        _item("A59 Recursion Drill", overdue=True),  # 1 line, moves under Overdue first
        _item("Practice Quiz", course="hist-205", overdue=True),  # already there
        _item("A62 Hashing"),  # new: an add
    )
    selection = select_items(items, open_lines({"plan.md": PLAN}))
    # Overdue first: A59 (1), then A54 (1), A55 (1); A58 (2) would make 5, so it waits.
    assert [i.name for i in selection.changes] == [
        "A59 Recursion Drill",
        "A54 Linked Lists",
        "A55 Stacks",
    ]
    assert [i.name for i in selection.adds] == ["A62 Hashing"]
    assert selection.spilled == 1
