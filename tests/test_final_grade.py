"""Protected final grades follow the audited rules and exam release settings."""
import json

import pytest

from sync.combined_checkoffs import merge_exam_checkmarks
from sync.exam_publication import visible_records
from sync.final_grade import _letter, final_letter
from sync.gradescope_exam import EXAM_OPPORTUNITIES
from sync.gradescope_exam2 import EXAM2_OPPORTUNITIES
from sync.simple_generate import write_simple_release
from test_exam2_combined import labs, exam


@pytest.mark.parametrize('n, covered, purple, shiny, missing, expected', [
    (8, 8, 16, 3, 1, 'A+'),
    (8, 7, 12, 1, 1, 'A'),
    (8, 7, 8, 0, 3, 'A-'),
    (8, 6, 8, 0, 0, 'B+'),
    (8, 5, 5, 0, 0, 'B-'),
    (8, 5, 8, 0, 6, 'B-'),
    (8, 5, 7, 0, 6, 'C+'),
    (8, 2, 2, 0, 12, 'C-'),
    (8, 0, 0, 0, 16, None),
    (5, 3, 4, 0, 0, 'A-'),
    (5, 3, 7, 1, 1, 'A-'),
    (5, 3, 5, 0, 2, 'B+'),
])
def test_cutoffs(n, covered, purple, shiny, missing, expected):
    assert _letter(n, covered, purple, shiny, missing) == expected


def both_exams():
    records = merge_exam_checkmarks(labs(), exam(EXAM_OPPORTUNITIES))
    return merge_exam_checkmarks(records, exam(), opportunities=EXAM2_OPPORTUNITIES)


def test_final_release(tmp_path):
    records = both_exams()
    output = tmp_path / 'students'
    student = output / 'abc123'
    path = student / 'checkoffs.json'
    roster = tmp_path / 'student-names.csv'
    flags = dict(exam3_visible=True, exam_retry_visible=True, exam4_visible=True)
    write_simple_release(records, output, **flags)
    assert 'final_grade' not in json.loads(path.read_text())  # no course
    roster.write_text('NetID,Class\nabc123,5581\n')
    write_simple_release(records, output)
    assert json.loads(path.read_text())['final_grade'] == 'A+'
    assert path.stat().st_mode & 0o777 == 0o640
    assert not (student / 'final-grade.json').exists()
    assert 'A+' not in (student / 'index.html').read_text()
    assert 'final_grade' not in records[0]
    write_simple_release(visible_records(records, False), output, **flags)
    assert 'final_grade' not in json.loads(path.read_text())
    roster.write_text('NetID,Class\nabc123,5580\n')
    write_simple_release(records, output, **flags)
    assert json.loads(path.read_text())['final_grade'] == 'B-'
    write_simple_release(records, output, **{**flags, 'exam4_visible': False})
    assert 'final_grade' not in json.loads(path.read_text())


def test_retry_and_merged_standards():
    record = both_exams()[0]

    def met(*questions):
        return [{'id': f'q{i}', 'normal_credit': 'met'} for i in questions]

    record['exam_summaries'] = {
        'exam3': met(6), 'exam_retry': met(6, 7), 'exam4': met(7, 8, 9),
    }
    # Exams 1–2 give 15 purples. Exam 3 blocks retry Q6, Exam 4 leaves Q7 eligible.
    assert final_letter(record) == 'A+'
    # Without Q7 on Exam 4, S6 and S7 each lack one mark.
    record['exam_summaries']['exam4'] = met(8, 9)
    assert final_letter(record) == 'A-'
    # Q9 alone supplies coverage in the merged S8/S9 group.
    record['exam_summaries']['exam4'] = met(6, 7, 9)
    assert final_letter(record) == 'A+'
