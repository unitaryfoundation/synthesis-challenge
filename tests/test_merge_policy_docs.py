"""The docs describe the merge rules GitHub enforces on main (#659): required checks, no required review, no merge queue."""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = ["README.md", "CONTRIBUTING.md", "AGENTS.md", "SUBMIT.md", ".github/CODEOWNERS"]
REQUIRED_REVIEW = re.compile(r"needs? a code owner|requires? a code owner|code-owner review (is required|of that diff)", re.I)


def test_docs_claim_no_required_code_owner_review_or_merge_queue():
    for rel in DOCS:
        text = " ".join((ROOT / rel).read_text(encoding="utf-8").split())
        assert not REQUIRED_REVIEW.search(text), rel
        for m in re.finditer(r"merge queue", text, re.I):
            assert re.search(r"\bno $", text[max(0, m.start() - 3):m.start()], re.I), (rel, text[m.start() - 60:m.end()])


def test_contributing_has_the_merge_policy():
    text = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    section = text.split("## Merge policy\n", 1)[1].split("\n## ", 1)[0]
    for phrase in ("`checks` and `tests`", "requires no review", "bypass", "no merge queue and no auto-merge", ".github/CODEOWNERS"):
        assert phrase in section, phrase
