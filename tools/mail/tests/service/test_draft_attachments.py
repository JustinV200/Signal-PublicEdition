"""A reply draft with attachments: uploaded as multipart, threaded, with the files as MIME parts."""

import json
from email import message_from_bytes, policy
from pathlib import Path

from support.fakes import FakeSession, make_service

from mail_tool.config import Settings, UploadSettings
from mail_tool.gmail import DraftContent

CSV = b"name,score\nAda,10\n"
PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256))
ORIGINAL = {
    "id": "orig",
    "threadId": "t9",
    "payload": {
        "headers": [
            {"name": "Message-ID", "value": "<abc@mail.example>"},
            {"name": "Subject", "value": "Scores"},
        ]
    },
}


def test_reply_draft_with_attachments_has_the_files_as_parts_and_joins_the_thread(
    tmp_path: Path,
) -> None:
    (tmp_path / "scores.csv").write_bytes(CSV)
    (tmp_path / "chart.png").write_bytes(PNG)
    session = FakeSession(
        {
            ("GET", "messages/orig"): ORIGINAL,
            ("POST", "upload/drafts"): {"id": "r-1", "message": {"id": "m2", "threadId": "t9"}},
        }
    )
    settings = Settings(uploads=UploadSettings(roots=(str(tmp_path),)))
    content = DraftContent(to="bob@example.com", subject="", body="Here you go.")
    paths = [str(tmp_path / "scores.csv"), str(tmp_path / "chart.png")]

    result = make_service(session, settings=settings).create_draft(
        "personal", content, "orig", paths
    )

    assert result == {"draft_id": "r-1", "message_id": "m2", "thread_id": "t9"}
    [(_method, path, upload)] = [call for call in session.calls if call[0] == "POST"]
    assert path == "upload/drafts"  # Gmail's upload endpoint, not the JSON one
    assert upload["params"] == {"uploadType": "multipart"}
    header = f"Content-Type: {upload['headers']['Content-Type']}\r\n\r\n".encode()
    metadata_part, message_part = message_from_bytes(
        header + upload["data"], policy=policy.default
    ).get_payload()
    assert json.loads(metadata_part.get_content()) == {"message": {"threadId": "t9"}}
    draft = message_part.get_content()
    assert draft["In-Reply-To"] == "<abc@mail.example>"
    assert draft["Subject"] == "Re: Scores"
    body, csv_part, png_part = draft.iter_parts()
    assert body.get_content().strip() == "Here you go."
    assert (csv_part.get_filename(), csv_part.get_content_type()) == ("scores.csv", "text/csv")
    assert (png_part.get_filename(), png_part.get_content_type()) == ("chart.png", "image/png")
    assert csv_part.get_payload(decode=True) == CSV
    assert png_part.get_payload(decode=True) == PNG
