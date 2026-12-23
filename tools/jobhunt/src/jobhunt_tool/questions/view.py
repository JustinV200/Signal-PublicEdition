"""The questions view: which questions are open, which rows can retry. Pure, no file access.

Decisions in one place: a question is the same question across applications (one id); an
application is open while its row says needs-info (or it has no row yet) and it isn't
skipped; a needs-info row can retry once every question registered for it is answered.
"""

from dataclasses import replace

from jobhunt_tool.questions.model import Asked, Question

NEEDS_INFO = "needs-info"


def group_questions(adds: list[dict]) -> dict[str, Question]:
    """Every registered question by id, each listing all the applications that asked it."""
    grouped: dict[str, Question] = {}
    for add in adds:
        asked = Asked(add["url"], add["company"], add["title"], add["at"])
        known = grouped.get(add["id"])
        if known is None:
            grouped[add["id"]] = Question(
                add["id"],
                add["text"],
                add["kind"],
                tuple(add["options"]),
                tuple(add["form_options"]),
                (asked,),
            )
        else:
            grouped[add["id"]] = replace(known, asked=(*known.asked, asked))
    return grouped


def open_questions(
    questions: dict[str, Question], skipped: set[str], rows: list[dict], answers: dict[str, str]
) -> list[Question]:
    """The unanswered questions with at least one open application, most-asked first.

    Each question's `asked` holds only its open applications, oldest first, named from
    the csv row when there is one.
    """
    row_of = {row["url"]: row for row in rows}
    found: list[Question] = []
    for question in questions.values():
        if question.id in answers:
            continue
        asked = []
        for a in sorted(question.asked, key=lambda a: a.at):
            row = row_of.get(a.url)
            if a.url in skipped or (row is not None and row["status"] != NEEDS_INFO):
                continue
            asked.append(replace(a, company=row["company"], title=row["title"]) if row else a)
        if asked:
            found.append(replace(question, asked=tuple(asked)))
    return sorted(found, key=lambda q: (-len(q.asked), q.asked[0].at))


def _question_dict(question: Question) -> dict:
    return {
        "id": question.id,
        "text": question.text,
        "kind": question.kind,
        "options": list(question.options),
        "form_options": list(question.form_options),
        "asked": [
            {"url": a.url, "company": a.company, "title": a.title, "at": a.at}
            for a in question.asked
        ],
    }


def _row_dict(row: dict) -> dict:
    return {"url": row["url"], "company": row["company"], "title": row["title"]}


def build_view(
    adds: list[dict], skipped: set[str], rows: list[dict], answers: dict[str, str]
) -> dict:
    """questions, retry, skipped, unregistered and answered, from the files' contents."""
    questions = group_questions(adds)
    ids_of: dict[str, set[str]] = {}
    for add in adds:
        ids_of.setdefault(add["url"], set()).add(add["id"])
    # The last row for a url is its current state.
    current = {r["url"]: r for r in rows}
    needing = {url: row for url, row in current.items() if row["status"] == NEEDS_INFO}
    return {
        "questions": [_question_dict(q) for q in open_questions(questions, skipped, rows, answers)],
        "retry": [
            _row_dict(row)
            for url, row in needing.items()
            if url not in skipped and url in ids_of and ids_of[url] <= answers.keys()
        ],
        "skipped": [_row_dict(row) for url, row in needing.items() if url in skipped],
        "unregistered": sum(1 for url in needing if url not in skipped and url not in ids_of),
        "answered": len(answers),
    }


def view_json(view: dict, unreadable: int, csv_error: str | None, schedule: dict) -> dict:
    """The view plus its read warnings and the schedule fields, as the CLI prints it."""
    return {**view, "unreadable": unreadable, "csv_error": csv_error, **schedule}
