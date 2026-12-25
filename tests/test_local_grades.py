import json
import sys

import pytest

from scripts import pull_local_grades, set_exam_retry_visibility
from scripts.refresh_combined_dashboard import _acquire_lock
from sync.exam_publication import write_publication_state, visible_records
from sync.local_grades import load_local_grades
from sync.simple_generate import EXAM3_HIDDEN_RULE, EXAM_RETRY_HIDDEN_RULE, update_authorization_files, write_simple_release
from test_exam2_combined import merged
from test_examiner_exports import batch


def setup(tmp_path, monkeypatch, *, visible=False, require_hidden=False):
    source = tmp_path / 'exports'
    state_path = tmp_path / 'private' / 'state.json'
    lock = tmp_path / 'private' / 'refresh.lock'
    output = tmp_path / 'served' / 'students'
    record = merged()
    netid = record['student']['netid']
    batch(source, email=netid + '@cornell.edu')
    (tmp_path / 'pdfs').mkdir()
    (tmp_path / 'pdfs' / '123.pdf').write_bytes(b'%PDF-1.4 synthetic scan')
    state = {'schema_version': 1, 'visible': False, 'exam3_visible': visible,
             'collected_at': '2026-10-27T12:00:00Z', 'records': [record]}
    write_publication_state(state_path, state)
    write_simple_release(visible_records(state['records'], False), output, exam3_visible=visible)
    monkeypatch.setattr(sys, 'argv', ['pull_local_grades', str(source), '--state', str(state_path),
                        '--output', str(output), '--lock-file', str(lock)] +
                        (['--require-hidden'] if require_hidden else []))
    return source, state_path, output, lock, netid


@pytest.mark.parametrize('visible', [False, True])
def test_offline_import_preserves_grades_visibility_and_state(tmp_path, monkeypatch, visible):
    source, state, output, lock, netid = setup(tmp_path, monkeypatch, visible=visible)
    pdfs = source.parent / 'pdfs'
    cache = tmp_path / 'cache'
    cache.mkdir()
    source = source.rename(cache / 'examiner-exports')
    sys.argv[1] = str(source)
    sys.argv.extend(['--pdfs', str(pdfs)])
    old_state = state.read_bytes()
    student = output / netid
    old_grades = (student / 'checkoffs.json').read_bytes()
    # A network call is always a bug in this command.
    import socket
    monkeypatch.setattr(socket.socket, 'connect', lambda *args: pytest.fail("Unexpected network call"))
    pull_local_grades.main()
    assert state.read_bytes() == old_state
    published = json.loads((student / 'checkoffs.json').read_text())
    expected = json.loads(old_grades)
    if visible:
        expected['exam_summaries'] = {'exam3': [{'id': 'q1', 'normal_credit': 'met'}]}
    assert published == expected
    document = json.loads((student / 'exam3.json').read_text())
    assert document['published_at'] != json.loads(old_grades)['updated_at']
    assert document['exported_at'] == '2026-11-11T01:00:00Z'
    assert (EXAM3_HIDDEN_RULE in (student / '.htaccess').read_text()) is not visible
    assert not list(output.rglob('manifest.json'))
    pdf = student / 'exam3.pdf'
    assert pdf.read_bytes() == b'%PDF-1.4 synthetic scan'
    inode = pdf.stat().st_ino
    # Filename identity is sufficient: the immutable source is not recopied.
    (pdfs / '123.pdf').write_bytes(b'not copied again')
    pull_local_grades.main()
    assert pdf.stat().st_ino == inode
    assert pdf.read_bytes() == b'%PDF-1.4 synthetic scan'
    pdfs.rename(tmp_path / 'removed-pdfs')
    pull_local_grades.main()
    assert pdf.stat().st_ino == inode
    write_simple_release(visible_records(json.loads(state.read_text())['records'], False), output,
                         exam3_visible=visible)
    assert pdf.stat().st_ino == inode
    assert json.loads((student / 'checkoffs.json').read_text()) == published


@pytest.mark.parametrize('failure', ['visible', 'missing_state', 'invalid_export', 'locked', 'missing_pdf'])
def test_failed_import_preserves_live_release(tmp_path, monkeypatch, failure):
    source, state, output, lock, netid = setup(tmp_path, monkeypatch,
        visible=failure == 'visible', require_hidden=True)
    before = {p.relative_to(output): p.read_bytes() for p in output.rglob('*') if p.is_file()}
    handle = None
    if failure == 'missing_state':
        state.unlink()
    elif failure == 'invalid_export':
        next(source.glob('student-*/123.json')).write_text('{}')
    elif failure == 'locked':
        handle = _acquire_lock(lock)
    elif failure == 'missing_pdf':
        (source.parent / 'pdfs' / '123.pdf').unlink()
    try:
        with pytest.raises(SystemExit):
            pull_local_grades.main()
    finally:
        if handle:
            handle.close()
    assert before == {p.relative_to(output): p.read_bytes() for p in output.rglob('*') if p.is_file()}


def test_manual_pull_is_a_noop_without_a_completed_batch(tmp_path, monkeypatch, capsys):
    source, state, output, lock, netid = setup(tmp_path, monkeypatch)
    pull_local_grades.main()
    review = output / netid / 'exam3.json'
    original = review.read_bytes()
    source.rename(tmp_path / 'removed-export-cache')
    pull_local_grades.main()
    source.mkdir()
    (source / '.building-incomplete').mkdir()
    pull_local_grades.main()
    assert review.read_bytes() == original
    assert capsys.readouterr().out.count('No completed exports') == 2


def test_manifest_selects_adapter_and_rejects_unknown_exam(tmp_path):
    folder = batch(tmp_path)
    assert set(load_local_grades(tmp_path, {'abc123'})) == {'exam3.json'}
    manifest = folder / 'manifest.json'
    value = json.loads(manifest.read_text())
    value['exam'] = 5
    manifest.write_text(json.dumps(value))
    with pytest.raises(ValueError, match='Unsupported'):
        load_local_grades(tmp_path, {'abc123'})


def test_explicit_pdf_refresh_replaces_cached_scan(tmp_path, monkeypatch):
    source, state, output, lock, netid = setup(tmp_path, monkeypatch)
    pull_local_grades.main()
    original_state = state.read_bytes()
    pdf = output / netid / 'exam3.pdf'
    original_inode = pdf.stat().st_ino
    (source.parent / 'pdfs' / '123.pdf').write_bytes(b'%PDF-1.4 corrected synthetic scan')
    monkeypatch.setattr(sys, 'argv', [*sys.argv, '--refresh-pdfs'])
    pull_local_grades.main()
    assert pdf.read_bytes() == b'%PDF-1.4 corrected synthetic scan'
    assert pdf.stat().st_ino != original_inode
    assert state.read_bytes() == original_state
    (source.parent / 'pdfs' / '123.pdf').unlink()
    before = {p.relative_to(output): p.read_bytes() for p in output.rglob('*') if p.is_file()}
    with pytest.raises(SystemExit):
        pull_local_grades.main()
    assert before == {p.relative_to(output): p.read_bytes() for p in output.rglob('*') if p.is_file()}


def test_exam_retry_imports_beside_exam3_and_is_hidden_until_released(tmp_path, monkeypatch):
    source, state, output, lock, netid = setup(tmp_path, monkeypatch, visible=True)
    pull_local_grades.main()
    retry = tmp_path / 'retry' / 'exports'
    batch(retry, email=netid + '@cornell.edu', exam='retry')
    (tmp_path / 'retry' / 'pdfs').mkdir()
    (tmp_path / 'retry' / 'pdfs' / '123.pdf').write_bytes(b'%PDF-1.4 synthetic retry scan')
    monkeypatch.setattr(sys, 'argv', ['pull_local_grades', str(retry), '--state', str(state), '--output', str(output),
                                      '--lock-file', str(lock), '--require-hidden'])
    pull_local_grades.main()     # Exam 3 is visible; the retry is not, so this is allowed.
    student = output / netid
    assert json.loads((student / 'exam_retry.json').read_text())['exam'] == 'retry'
    assert (student / 'exam_retry.pdf').read_bytes() == b'%PDF-1.4 synthetic retry scan'
    assert (student / 'exam3.pdf').read_bytes() == b'%PDF-1.4 synthetic scan'
    retry_page = (student / 'exam_retry' / 'index.html').read_text()
    assert '<h1>Exam Retry</h1>' in retry_page
    assert 'data-exam="retry" data-source="../exam_retry.json"' in retry_page
    htaccess = (student / '.htaccess').read_text()
    assert EXAM_RETRY_HIDDEN_RULE in htaccess and EXAM3_HIDDEN_RULE not in htaccess
    assert set(json.loads((student / 'checkoffs.json').read_text())['exam_summaries']) == {'exam3'}
    update_authorization_files(output)
    assert (student / '.htaccess').read_text() == htaccess
    # Pulling Exam 3 again keeps the retry's review and scan.
    monkeypatch.setattr(sys, 'argv', ['pull_local_grades', str(source), '--state', str(state), '--output', str(output),
                                      '--lock-file', str(lock)])
    pull_local_grades.main()
    assert (student / 'exam_retry.json').is_file() and (student / 'exam_retry.pdf').is_file()

    monkeypatch.setattr(sys, 'argv', ['set_exam_retry_visibility', 'on', str(state), str(output),
                                      '--lock-file', str(lock)])
    set_exam_retry_visibility.main()
    update_authorization_files(output)
    assert EXAM_RETRY_HIDDEN_RULE not in (student / '.htaccess').read_text()
    assert set(json.loads((student / 'checkoffs.json').read_text())['exam_summaries']) == {'exam3', 'exam_retry'}
    assert 'data-reviews="exam3 exam_retry"' in (student / 'index.html').read_text()


def test_exam4_hidden_import_release_and_regrade(tmp_path, monkeypatch):
    from pathlib import Path
    from scripts import set_exam2_visibility, set_exam4_visibility
    from sync.exam_publication import load_publication_state, review_visibility
    from sync.simple_generate import EXAM4_HIDDEN_RULE

    source, state, output, lock, netid = setup(tmp_path, monkeypatch, visible=True)
    pull_local_grades.main()
    student = output / netid
    previous = (student / 'exam3.json').read_bytes()
    exam4 = tmp_path / 'exam_04' / 'exports'
    fixture = json.loads(Path('fixtures/exam4/synthetic-student.json').read_text())
    questions = fixture['questions']
    batch(exam4, exam=4, questions=questions, email=f'{netid}@cornell.edu')
    pdfs = exam4.parent / 'pdfs'
    pdfs.mkdir()
    (pdfs / '123.pdf').write_bytes(b'%PDF-1.4 Exam 4')
    args = ['pull_local_grades', str(exam4), '--state', str(state), '--output', str(output),
            '--lock-file', str(lock), '--require-hidden']
    monkeypatch.setattr(sys, 'argv', args)
    pull_local_grades.main()
    assert (student / 'exam3.json').read_bytes() == previous
    assert (student / 'exam4.pdf').read_bytes() == b'%PDF-1.4 Exam 4'
    document = json.loads((student / 'exam4.json').read_text())
    assert document['exam'] == 4 and document['questions'] == questions
    page = (student / 'exam4' / 'index.html').read_text()
    assert '<h1>Exam 4</h1>' in page and 'data-exam="4" data-source="../exam4.json"' in page
    assert 'data-pdf="../exam4.pdf"' in page
    assert questions[3]['comment'] not in page
    assert 'data-page="exam4"' in (student / 'index.html').read_text()

    def summaries():
        return json.loads((student / 'checkoffs.json').read_text())['exam_summaries']

    assert set(summaries()) == {'exam3'}
    assert 'data-reviews="exam3"' in (student / 'index.html').read_text()
    update_authorization_files(output)
    rules = (student / '.htaccess').read_text()
    assert EXAM4_HIDDEN_RULE in rules and EXAM_RETRY_HIDDEN_RULE in rules and EXAM3_HIDDEN_RULE not in rules

    def switch(module, mode):
        monkeypatch.setattr(sys, 'argv', ['switch', mode, str(state), str(output), '--lock-file', str(lock)])
        module.main()

    switch(set_exam4_visibility, 'on')
    switch(set_exam2_visibility, 'on')
    saved = load_publication_state(state)
    assert saved['exam4_visible'] and saved['exam3_visible'] and saved['visible']
    assert set(summaries()) == {'exam3', 'exam4'}
    assert 'data-reviews="exam3 exam4"' in (student / 'index.html').read_text()
    fields = ('id', 'standard', 'credit_kind', 'normal_credit')
    expected = [{key: q[key] for key in fields} for q in questions]
    assert summaries()['exam4'] == expected
    monkeypatch.setattr(sys, 'argv', args)
    with pytest.raises(SystemExit):
        pull_local_grades.main()

    correction = {**questions[3], 'normal_credit': 'met', 'comment': "Regraded."}
    batch(exam4, 2, exam=4, questions=[correction], email=f'{netid}@cornell.edu')
    write_simple_release(saved['records'], output, local_grade_sources={exam4: pdfs, source: tmp_path / 'pdfs'},
                         **review_visibility(saved))
    assert json.loads((student / 'exam4.json').read_text())['questions'] == [*questions[:3], correction, questions[4]]
    expected[3]['normal_credit'] = 'met'
    assert summaries()['exam4'] == expected
    assert EXAM4_HIDDEN_RULE not in (student / '.htaccess').read_text()
    switch(set_exam4_visibility, 'off')
    assert set(summaries()) == {'exam3'}
    assert 'data-reviews="exam3"' in (student / 'index.html').read_text()
    assert EXAM4_HIDDEN_RULE in (student / '.htaccess').read_text()
    assert (student / 'exam4.pdf').is_file()
    assert (student / 'exam3.json').read_bytes() == previous


def test_5581_publication_filters_later_work_even_after_visibility_changes(tmp_path, monkeypatch):
    from copy import deepcopy
    from sync.checkoff_mappings import COLUMN_MAPPINGS
    from sync.combined_checkoffs import merge_checkoffs_with_autograders, merge_exam_checkmarks
    from sync.gradescope_exam import EXAM_OPPORTUNITIES
    from sync.gradescope_exam2 import EXAM2_OPPORTUNITIES
    from sync.simple_checkoffs import rows_to_simple_records
    from sync.simple_generate import EXAM4_HIDDEN_RULE
    from test_exam2_combined import exam
    from test_lab89 import NOW, lab9_snapshot

    roster = tmp_path / 'student-names.csv'
    monkeypatch.setattr('sync.staff_roster.STAFF_ROSTER_PATH', roster)
    roster.write_text('NetID,Class\nabc123,5581\nxy99,4580\n')
    row = {**dict.fromkeys(COLUMN_MAPPINGS, True), 'NetID': 'abc123', 'Lab 10 - Others': 'S1 S2'}
    manual = rows_to_simple_records([row], updated_at=NOW, worksheet="Lab Checkoffs")
    records = merge_checkoffs_with_autograders(manual, lab9_snapshot())
    records = merge_exam_checkmarks(records, exam(EXAM_OPPORTUNITIES))
    records = merge_exam_checkmarks(records, exam(), opportunities=EXAM2_OPPORTUNITIES)
    other = deepcopy(records[0])
    other['student']['netid'] = 'xy99'
    records.append(other)
    original = deepcopy(records)
    output = tmp_path / 'students'
    student = output / 'abc123'
    retry = tmp_path / 'exports'
    batch(retry, exam='retry')
    flags = dict(exam3_visible=True, exam_retry_visible=True, exam4_visible=True)
    write_simple_release(records, output, local_grades=retry, **flags)
    assert records == original
    assert json.loads((output / 'xy99/checkoffs.json').read_text()) == {**other, 'final_grade': 'B-'}
    assert (output / 'xy99/exam_retry/index.html').exists()
    data = json.loads((student / 'checkoffs.json').read_text())
    assert data['student']['course'] == '5581'
    assert 'exam_summaries' not in data
    assert [s['id'] for s in data['standards']] == ['S1', 'S2', 'S3', 'S4', 'S5']
    marks = {m['id'].split('-')[0] for s in data['standards'] for m in s['checkmarks']}
    assert marks == {'lab1', 'lab2', 'lab3', 'lab4', 'lab5', 'exam1', 'exam2'}
    html = (student / 'index.html').read_text()
    assert 'data-course="5581"' in html and 'data-page="exam' not in html
    assert not any((student / stem).exists() for stem in ('exam3', 'exam_retry', 'exam4'))
    update_authorization_files(output)
    rules = (student / '.htaccess').read_text()
    assert all(rule in rules for rule in (EXAM3_HIDDEN_RULE, EXAM_RETRY_HIDDEN_RULE, EXAM4_HIDDEN_RULE))
    # Correcting the private roster restores the saved retry without a re-import.
    roster.write_text('NetID,Class\nabc123,5580\nxy99,4580\n')
    write_simple_release(records, output, **flags)
    restored = json.loads((student / 'checkoffs.json').read_text())
    assert 'exam_retry' in restored['exam_summaries']
    assert restored['standards'] == original[0]['standards']
