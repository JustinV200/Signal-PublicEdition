"""Tests for ReplySentences: cutting main's streamed text into sentences, each spoken once."""

from audiohub.main_link import ReplySentences

PART_A, PART_B = ("m1", 0), ("m1", 1)


def test_deltas_give_each_sentence_once_and_the_whole_block_gives_the_rest():
    sentences = ReplySentences()
    assert sentences.add_delta(PART_A, "Hi. I am") == ["Hi."]
    assert sentences.add_delta(PART_A, " here, e.g. at") == []  # "e.g." doesn't end it
    assert sentences.add_delta(PART_A, " home. The") == ["I am here, e.g. at home."]
    assert sentences.add_whole(PART_A, "Hi. I am here, e.g. at home. The end") == ["The end"]
    assert sentences.flush() == []


def test_a_new_part_finishes_the_last_and_a_cut_off_part_is_dropped():
    sentences = ReplySentences()
    assert sentences.add_delta(PART_A, "One. Two") == ["One."]
    # A whole block with no deltas before it (block-at-a-time streaming) is spoken in full.
    assert sentences.add_whole(PART_B, "Three. Four.") == ["Two", "Three.", "Four."]
    sentences.add_delta(("m2", 0), "Half a sent")
    sentences.drop_open_part()
    assert sentences.flush() == []
