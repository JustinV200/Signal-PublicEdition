"""`ReplySentences`: cuts main's streamed reply into whole sentences as they complete.

The daemon streams each text block ("part", keyed by message id and part
number) as `delta` events, then sends the whole block once as a `message`
that replaces those deltas. Speaking a sentence as soon as it is complete
means the user hears the start of a long answer while main still writes the
rest. Sentences are cut by `audiohub.tts.split_sentences`: a sentence counts
as complete once more text follows its ending, so all but the last chunk of
the text so far are ready.
"""

from collections.abc import Hashable

from audiohub.tts import split_sentences


class ReplySentences:
    """Turns one turn's deltas and whole blocks into sentences, each returned once."""

    def __init__(self) -> None:
        """Start with no open part."""
        self._key: Hashable | None = None
        self._text = ""
        self._sent_count = 0

    def add_delta(self, key: Hashable, text: str) -> list[str]:
        """Add streamed text to part `key`.

        Returns:
            The sentences now complete: the rest of a part that just ended
            (a new key), then the new part's finished sentences.
        """
        ready = self._switch_to(key)
        self._text += text
        chunks = split_sentences(self._text)
        # The last chunk may still grow, so it waits for more text or the whole block.
        new = chunks[self._sent_count : -1]
        self._sent_count += len(new)
        return ready + new

    def add_whole(self, key: Hashable, text: str) -> list[str]:
        """Part `key` is complete with `text` (replacing its deltas).

        Returns:
            Every sentence of it not returned yet (after any other open part's rest).
        """
        ready = self._switch_to(key)
        sent_count = self._sent_count
        self._reset()
        return ready + split_sentences(text)[sent_count:]

    def drop_open_part(self) -> None:
        """Forget the open part unspoken (its reply was cut off)."""
        self._reset()

    def flush(self) -> list[str]:
        """The turn ended: the open part's sentences not returned yet."""
        rest = split_sentences(self._text)[self._sent_count :]
        self._reset()
        return rest

    def _switch_to(self, key: Hashable) -> list[str]:
        """Make `key` the open part; returns the rest of the part it replaces, if any."""
        if key == self._key:
            return []
        rest = self.flush()
        self._key = key
        return rest

    def _reset(self) -> None:
        self._key, self._text, self._sent_count = None, "", 0
