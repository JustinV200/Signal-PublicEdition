# daemon.session.saved

What `SessionStore` writes beside the records in `agents.json`, and its file handling.

- `files.py`: replace the file (tried twice when it's open) and copy it aside.
- `first_prompts.py`: the `first_prompts` map (`{agent id: {prompts, is_sending}}`), what a manager
  throttled mode holds back before its first turn was told (`daemon/session/README.md`).
- `marks.py` (`Conversations`): the `conversations` map (`daemon/room_mark/README.md`), giving
  loaded and saved records their marks.
- `model_why.py`: the `model_why` map (`{agent id: sentence}`), why each agent runs on its model.
- `named.py`: the `named` map (`{agent id: setup id}`), the owner's named managers
  (`daemon/named/README.md`).
- `needs_owner.py`: the `needs_owner` map (`{agent id: epoch s}`), also read under the key's earlier name, and the cap that keeps the
  newest 100 flagged finished records past the ordinary cap.

Depends on `daemon.room_mark` and `session.record`.
