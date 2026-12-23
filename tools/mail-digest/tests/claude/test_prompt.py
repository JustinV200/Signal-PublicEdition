"""mail_digest.claude.prompt: the composed system prompt is the routine, then the shared rules."""

from mail_digest.claude import compose_prompt
from mail_digest.settings import PROMPT_PATH, SHARED_RULES_PATH


def test_the_digest_prompt_ends_with_the_rules_with_its_tag_filled_in(tmp_path):
    school = ("school.example.edu", "lms.example.edu")
    out = compose_prompt(PROMPT_PATH, "(mail)", tmp_path / "p.md", school)
    text = out.read_text(encoding="utf-8")
    rules = SHARED_RULES_PATH.read_text(encoding="utf-8").replace("{tag}", "(mail)")
    assert "`school.example.edu`" in text and "`lms.example.edu`" in text
    assert "{school-" not in text
    assert text.endswith(rules)
    assert "{tag}" not in text and "with ` (mail)`" in text
