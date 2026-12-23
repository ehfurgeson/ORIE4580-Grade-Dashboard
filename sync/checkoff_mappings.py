"""Executable Lab mapping mirrored from the reviewed ``docs/standards.md`` tables."""
from __future__ import annotations

import re

LAB_MAPPING_VERSION = 'lab-mapping-v9'

# One list cell can award several independent manual checks.
LAB10_OTHERS_HEADERS = frozenset({'Lab 10 - Others', 'Lab 10 - others'})
LAB10_OTHERS_MAPPINGS = {
    f'S{number}': (f'lab10-s{number}', f"Lab 10 · S{number}") for number in range(1, 8)
}

# Each checkbox column belongs to exactly one syllabus checkmark opportunity.
# Multiple columns with the same opportunity ID must all be complete to earn it.
COLUMN_MAPPINGS = {
    "Lab 1 - Q1.3": ('S1', "lab1-q1-2", "Lab 1 · Q1–2"),
    "Lab 1 - Q2.3": ('S1', "lab1-q1-2", "Lab 1 · Q1–2"),
    "Lab 1 - Q2.4": ('S1', "lab1-q1-2", "Lab 1 · Q1–2"),
    "Lab 1 - Q3": ('S1', "lab1-q3", "Lab 1 · Q3"),
    "Lab 2 - Q1": ('S1', "lab2-q1", "Lab 2 · Q1"),
    "Lab 2 - Q2": ('S2', "lab2-q2", "Lab 2 · Q2"),
    "Lab 2 - Q3": ('S2', "lab2-q3", "Lab 2 · Q3"),
    "Lab 3 - Q1": ('S2', "lab3-q1", "Lab 3 · Q1"),
    "Lab 3 - Q2": ('S3', "lab3-q2", "Lab 3 · Q2.1–2.4"),
    "Lab 3 - Q2.1": ('S3', "lab3-q2", "Lab 3 · Q2.1–2.4"),
    "Lab 3 - Q2.2": ('S3', "lab3-q2", "Lab 3 · Q2.1–2.4"),
    "Lab 3 - Q2.3": ('S3', "lab3-q2", "Lab 3 · Q2.1–2.4"),
    "Lab 3 - Q2.4": ('S3', "lab3-q2", "Lab 3 · Q2.1–2.4"),
    "Lab 3 - Q3": ('S3', "lab3-q3", "Lab 3 · Q3"),
    "Lab 4 - Q1": ('S3', "lab4-q1", "Lab 4 · Q1"),
    "Lab 4 - Q2": ('S4', "lab4-q2", "Lab 4 · Q2"),
    "Lab 4 - Q3": ('S5', "lab4-q3", "Lab 4 · Q3"),
    "Lab 5 - Q1": ('S3', "lab5-q1", "Lab 5 · Q1"),
    "Lab 5 - Q2": ('S4', "lab5-q2", "Lab 5 · Q2"),
    "Lab 5 - Q3": ('S5', "lab5-q3", "Lab 5 · Q3"),
    "Lab 6 - Q1": ('S5', "lab6-q1", "Lab 6 · Q1"),
    "Lab 6 - Q2": ('S6', "lab6-q2", "Lab 6 · Q2"),
    "Lab 7 - Q1": ('S6', "lab7-q1", "Lab 7 · Q1"),
    "Lab 7 - Q2": ('S7', "lab7-q2", "Lab 7 · Q2"),
    "Lab 8 - Q1": ('S8', "lab8-q1", "Lab 8 · Q1"),
    "Lab 9 - Q1": ('S7', "lab9-q1", "Lab 9 · Q1"),
    "Lab 9 - Q2": ('S9', "lab9-q2", "Lab 9 · Q2"),
    "Lab 10 - S8": ('S8', "lab10-s8", "Lab 10 · S8"),
    "Lab 10 - S9": ('S9', "lab10-s9", "Lab 10 · S9"),
}

# Each mapped opportunity must use exactly one approved Sheet-header group.
# Lab 3 Q2 supports either its legacy aggregate checkbox or all four milestones.
OPPORTUNITY_HEADER_GROUPS = {
    "lab1-q1-2": (frozenset({"Lab 1 - Q1.3", "Lab 1 - Q2.3", "Lab 1 - Q2.4"}),),
    "lab1-q3": (frozenset({"Lab 1 - Q3"}),),
    "lab2-q1": (frozenset({"Lab 2 - Q1"}),),
    "lab2-q2": (frozenset({"Lab 2 - Q2"}),),
    "lab2-q3": (frozenset({"Lab 2 - Q3"}),),
    "lab3-q1": (frozenset({"Lab 3 - Q1"}),),
    "lab3-q2": (
        frozenset({"Lab 3 - Q2"}),
        frozenset({"Lab 3 - Q2.1", "Lab 3 - Q2.2", "Lab 3 - Q2.3", "Lab 3 - Q2.4"}),
        frozenset({
            "Lab 3 - Q2", "Lab 3 - Q2.1", "Lab 3 - Q2.2",
            "Lab 3 - Q2.3", "Lab 3 - Q2.4",
        }),
    ),
    "lab3-q3": (frozenset({"Lab 3 - Q3"}),),
    "lab4-q1": (frozenset({"Lab 4 - Q1"}),),
    "lab4-q2": (frozenset({"Lab 4 - Q2"}),),
    "lab4-q3": (frozenset({"Lab 4 - Q3"}),),
    "lab5-q1": (frozenset({"Lab 5 - Q1"}),),
    "lab5-q2": (frozenset({"Lab 5 - Q2"}),),
    "lab5-q3": (frozenset({"Lab 5 - Q3"}),),
    "lab6-q1": (frozenset({"Lab 6 - Q1"}),),
    "lab6-q2": (frozenset({"Lab 6 - Q2"}),),
    "lab7-q1": (frozenset({"Lab 7 - Q1"}),),
    "lab7-q2": (frozenset({"Lab 7 - Q2"}),),
    "lab8-q1": (frozenset({"Lab 8 - Q1"}),),
    "lab9-q1": (frozenset({"Lab 9 - Q1"}),),
    "lab9-q2": (frozenset({"Lab 9 - Q2"}),),
    **{
        opportunity: tuple(frozenset({header}) for header in sorted(LAB10_OTHERS_HEADERS))
        for opportunity, _ in LAB10_OTHERS_MAPPINGS.values()
    },
    "lab10-s8": (frozenset({"Lab 10 - S8"}),),
    "lab10-s9": (frozenset({"Lab 10 - S9"}),),
}


OPPORTUNITY_MAPPINGS = {
    opportunity: (standard, label) for standard, (opportunity, label) in LAB10_OTHERS_MAPPINGS.items()
}
for _standard, _opportunity, _label in COLUMN_MAPPINGS.values():
    if OPPORTUNITY_MAPPINGS.setdefault(_opportunity, (_standard, _label)) != (_standard, _label):
        raise RuntimeError(f"Inconsistent standard or label for {_opportunity}")
OPPORTUNITY_IDS = frozenset(OPPORTUNITY_MAPPINGS)
LAB10_OTHERS_IDS = frozenset(opportunity for opportunity, _ in LAB10_OTHERS_MAPPINGS.values())
MANUAL_ONLY_OPPORTUNITY_IDS = frozenset({
    "lab4-q1", "lab5-q1", "lab5-q2", "lab5-q3", "lab7-q1", "lab7-q2", "lab8-q1", "lab9-q2",
    *LAB10_OTHERS_IDS, "lab10-s8", "lab10-s9",
})
AUTOGRADER_OPPORTUNITY_IDS = frozenset({
    "lab1-q1-2", "lab1-q3", "lab2-q1", "lab2-q2", "lab2-q3",
    "lab3-q1", "lab3-q2", "lab3-q3", "lab4-q2", "lab4-q3",
    "lab6-q1", "lab6-q2", "lab9-q1",
})

if MANUAL_ONLY_OPPORTUNITY_IDS & AUTOGRADER_OPPORTUNITY_IDS:
    raise RuntimeError("manual-only and autograded opportunity policies overlap")
if MANUAL_ONLY_OPPORTUNITY_IDS | AUTOGRADER_OPPORTUNITY_IDS != OPPORTUNITY_IDS:
    raise RuntimeError("every mapped opportunity must have exactly one explicit policy")
if set(OPPORTUNITY_HEADER_GROUPS) != OPPORTUNITY_IDS:
    raise RuntimeError("every mapped opportunity must have approved Sheet-header groups")
for _opportunity_id, _groups in OPPORTUNITY_HEADER_GROUPS.items():
    _mapped_headers = {
        column for column, mapping in COLUMN_MAPPINGS.items()
        if mapping[1] == _opportunity_id
    }
    if _opportunity_id in LAB10_OTHERS_IDS:
        _mapped_headers.update(LAB10_OTHERS_HEADERS)
    if not _groups or any(not group for group in _groups) or set().union(*_groups) != _mapped_headers:
        raise RuntimeError("approved Sheet-header groups do not match the mapped columns")
LAB_ASSIGNMENT_PATTERN = re.compile(
    r"^\s*Lab\s*(?P<lab>[0-9]+)\s*[,;:\-]\s*Q\s*"
    r"(?P<start>[0-9]+)(?:\s*[-–—]\s*(?P<end>[0-9]+))?\s*$",
    re.IGNORECASE,
)


def is_mapped_header(header: str) -> bool:
    return header in COLUMN_MAPPINGS or header in LAB10_OTHERS_HEADERS


def opportunity_from_assignment_title(title: object) -> str | None:
    """Map an exact Lab N, QN[-N] convention to a known sheet opportunity.

    Non-lab assignments return None. A title containing "Lab" that does not
    match the convention or maps to no sheet opportunity raises ValueError so
    quizzes/exams are ignored while malformed labs fail closed.
    """
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Gradescope assignment title is missing")
    if not re.search(r"\blab\b", title, re.IGNORECASE):
        return None
    match = LAB_ASSIGNMENT_PATTERN.fullmatch(title)
    if not match:
        raise ValueError(f"Lab assignment title does not match the required convention: {title!r}")
    question = match.group("start")
    if match.group("end"):
        question += f"-{match.group('end')}"
    opportunity_id = f"lab{int(match.group('lab'))}-q{question}"
    if opportunity_id not in OPPORTUNITY_IDS:
        raise ValueError(f"Lab assignment has no Google Sheet opportunity mapping: {title!r}")
    return opportunity_id
