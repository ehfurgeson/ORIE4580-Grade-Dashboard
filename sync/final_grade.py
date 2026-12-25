"""Final letter grades for the protected dashboard, using the audited course cutoffs."""
from __future__ import annotations

from collections import Counter

from .gradescope_exam import EXAM_OPPORTUNITIES
from .gradescope_exam2 import EXAM2_OPPORTUNITIES

_REQUIRED = {item['id'] for item in (*EXAM_OPPORTUNITIES, *EXAM2_OPPORTUNITIES)}
# Retry must precede Exam 4. Only Exams 1–3 can block retry credit.
_TARGETS = {
    'exam3': 'S1 S2 S3 S4 S5 S6 S6 S7 S7*'.split(),
    'exam_retry': 'S1 S2 S3 S4 S5 S6 S7'.split(),
    'exam4': 'S1 S2 S3 S4 S5 S6 S7 S8 S9 S1* S3* S4* S6*'.split(),
}


def _letter(n: int, covered: int, purple: int, shiny: int, missing: int) -> str | None:
    half, q, third = n // 2, 3 * n // 4, (n + 2) // 3
    for grade, s, p, h, m in [
        ('A+', n, 2*n, third, 1),
        ('A', n-1, 3*n//2, 1, 1),
        ('A-', n-1, n, 0, third),
        ('B+', q, n, 0, third),
        ('B', q, q, 0, third),
        ('B-', q, q, 0, 2*third),
        ('C+', half, q, 0, 2*third),
        ('C', half, half, 0, 2*third),
        ('C-', n//4, n//4, 0, 2*n),
    ]:
        if shiny < h or missing > m:
            continue
        if covered >= s and purple >= p:
            return grade
        bonus = grade in ('B-', 'C+', 'C', 'C-') or (n == 5 and grade in ('A-', 'B+', 'B'))
        if bonus and covered >= s-1 and ((missing == 0 and purple >= p-1) or purple >= p+2):
            return grade
    return None


def final_letter(record: dict) -> str | None:
    """Use the already course-filtered release and its visible exam summaries."""
    short = record['student'].get('course') == '5581'
    n = 5 if short else 8
    boxes = [Counter() for _ in range(n)]
    seen = set()

    def group(standard):
        # S8 and S9 share two boxes.
        return boxes[min(int(standard[1:]), 8) - 1]

    for standard in record['standards']:
        box = group(standard['id'])
        for mark in standard['checkmarks']:
            seen.add(mark['id'])
            if mark['status'] == 'complete':
                box[mark['kind']] += 1
    if not _REQUIRED <= seen:
        return None

    summaries = {} if short else record.get('exam_summaries', {})
    for stem, targets in _TARGETS.items():
        mapping = {f'q{i}': target for i, target in enumerate(targets, 1)}
        for question in summaries.get(stem, []):
            target = mapping.pop(question['id'], None)
            if not target or question.get('standard', target.rstrip('*')) != target.rstrip('*'):
                return None
            if question['normal_credit'] != 'met':
                continue
            box = group(target.rstrip('*'))
            if stem == 'exam_retry' and (box['purple'] or box['shiny_purple']):
                continue
            star = (target.endswith('*') or question.get('credit_kind') == 'shiny_purple'
                    or question.get('shiny_credit') == 'met')
            box['shiny_purple' if star else 'purple'] += 1

    covered = purple = shiny = missing = 0
    for box in boxes:
        earned = min(2, box['purple']) + box['shiny_purple']
        covered += earned > 0
        purple += earned
        shiny += box['shiny_purple']
        missing += max(0, 2 - earned - box['green'])
    return _letter(n, covered, purple, shiny, missing)
