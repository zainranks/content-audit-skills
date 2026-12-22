import re
from pathlib import Path

import pytest

SKILLS = Path(__file__).resolve().parents[1] / "skills"
MAX_DESCRIPTION = 1024


def test_textnorm_copies_are_identical():
    a, b = (SKILLS / s / "scripts" / "textnorm.py" for s in ("content-audit", "content-optimization"))
    assert a.read_bytes() == b.read_bytes()


@pytest.mark.parametrize("name", ["content-audit", "content-optimization"])
def test_skill_file(name):
    text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
    head = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", text)
    assert head and head.group(1) == name
    assert len(head.group(2)) <= MAX_DESCRIPTION and ": " not in head.group(2)
    for link in re.findall(r"\]\((references/[^)#]+)", text):
        assert (SKILLS / name / link).exists(), link
