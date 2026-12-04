from copy import deepcopy
import json

import pytest

from scripts.migrate_lab10_publication import migrate_lab10_state
from sync.checkoff_mappings import COLUMN_MAPPINGS, MANUAL_ONLY_OPPORTUNITY_IDS
from sync.combined_checkoffs import merge_checkoffs_with_autograders, validate_combined_record
from sync.exam_publication import load_publication_state, write_publication_state
from sync.google_sheets_api import values_to_rows
from sync.simple_checkoffs import rows_to_simple_records
from sync.simple_generate import write_simple_release
from test_lab89 import NOW, lab9_snapshot
from test_exam2_combined import merged


@pytest.mark.parametrize('s8,s9', [(True, False), (False, True), (True, True), (False, False)])
def test_lab10_independent_manual_checks_publish_without_autograders(tmp_path, s8, s9):
    rows = [{**dict.fromkeys(COLUMN_MAPPINGS, False), 'NetID': 'abc123',
             'Lab 10 - S8': s8, 'Lab 10 - S9': s9}]
    manual = rows_to_simple_records(rows, updated_at=NOW, worksheet='Fake checkoffs')
    record = merge_checkoffs_with_autograders(manual, lab9_snapshot('failed'))[0]
    assert validate_combined_record(record) == []
    assert record['unmapped_columns'] == []
    assert {'lab10-s8', 'lab10-s9'} <= MANUAL_ONLY_OPPORTUNITY_IDS
    assert len(record['standards']) == 9
    for sid, complete in [('S8', s8), ('S9', s9)]:
        standard = next(s for s in record['standards'] if s['id'] == sid)
        mark = next(m for m in standard['checkmarks'] if m['id'] == f'lab10-{sid.lower()}')
        assert mark['status'] == ('complete' if complete else 'incomplete')
        assert [r['id'] for r in mark['requirements']] == ['manual']
    write_simple_release([record], tmp_path / 'students')
    assert json.loads((tmp_path / 'students/abc123/checkoffs.json').read_text()) == record


def test_lab10_headers_normalize_whitespace_and_reject_bad_checkboxes():
    rows = values_to_rows([['NetID', 'Lab 10 - S8 ', 'Lab 10 - S9 '], ['abc123', 'True', 'False']])
    assert rows_to_simple_records(rows, updated_at=NOW, worksheet='Fake')[0]['unmapped_columns'] == []
    for header in ['Lab 10 - S8', 'Lab 10 - S9']:
        with pytest.raises(ValueError, match='True/False'):
            rows_to_simple_records([{'NetID': 'abc123', header: 'pending'}], updated_at=NOW, worksheet='Fake')


@pytest.mark.parametrize('visible', [True, False])
@pytest.mark.parametrize('exam3_visible', [True, False])
@pytest.mark.parametrize('exam_retry_visible', [True, False])
def test_lab10_migration_preserves_saved_data_and_flags(tmp_path, visible, exam3_visible, exam_retry_visible):
    record = merged()
    record['unmapped_columns'] = ['Lab 10 - S8', 'Lab 10 - S9', 'Future lab']
    state = dict(schema_version=1, visible=visible, exam3_visible=exam3_visible,
                 exam_retry_visible=exam_retry_visible,
                 collected_at=record['updated_at'], records=[record])
    before = deepcopy(state)
    migrated = migrate_lab10_state(state)
    assert state == before
    assert migrated['records'][0]['unmapped_columns'] == ['Future lab']
    assert migrated['records'][0]['standards'] == before['records'][0]['standards']
    assert migrated['visible'] is visible and migrated['exam3_visible'] is exam3_visible
    assert migrated['exam_retry_visible'] is exam_retry_visible
    assert migrated['collected_at'] == before['collected_at']
    path = tmp_path / 'state.json'
    write_publication_state(path, migrated)
    assert load_publication_state(path) == migrated
    assert path.stat().st_mode & 0o777 == 0o600
    invalid = deepcopy(state)
    invalid['visible'] = 'false'
    with pytest.raises(ValueError):
        migrate_lab10_state(invalid)
    assert migrate_lab10_state(migrated) == migrated
