from pathlib import Path

import pytest

from sync.checkoff_mappings import COLUMN_MAPPINGS
from sync.combined_checkoffs import SCHEMA_VERSION
from sync.simple_checkoffs import rows_to_simple_records, validate_manual_record
from sync.simple_generate import (
    STAFF_USERS, render_staff_index, update_authorization_files, write_simple_release,
)
from sync.standards import STANDARDS


UPDATED_AT = "2026-09-17T12:00:00Z"


def make_rows():
    return [
        {
            "NetID": "abc123",
            "Lab 1 - Q1.3": "True",
            "Lab 1 - Q2.3": "True",
            "Lab 1 - Q2.4": "True",
            "Lab 1 - Q3": "False",
            "Lab 2 - Q1": "True",
            "Lab 2 - Q2": "True",
            "Lab 2 - Q3": "False",
        },
        {
            "NetID": "xy99",
            "Lab 1 - Q1.3": "False",
            "Lab 1 - Q2.3": "True",
            "Lab 1 - Q2.4": "True",
            "Lab 1 - Q3": "True",
            "Lab 2 - Q1": "False",
            "Lab 2 - Q2": "False",
            "Lab 2 - Q3": "True",
        },
    ]


def published_records(rows):
    """Combined records for exercising publication and authorization."""
    records = rows_to_simple_records(rows, updated_at=UPDATED_AT, worksheet="Lab Checkoffs")
    for record in records:
        record['schema_version'] = SCHEMA_VERSION
        for standard in record['standards']:
            for checkmark in standard['checkmarks']:
                checkmark['requirements'] = [
                    {
                        'id': 'manual', 'label': "Manual checkoff", 'source': 'google_sheets',
                        'status': checkmark['status'], 'details': checkmark['requirements'],
                    },
                    {
                        'id': 'autograder', 'label': "Autograder", 'source': 'gradescope',
                        'status': 'passed', 'details': [],
                    },
                ]
    return records


def test_wide_rows_map_headers_to_standards_and_aggregate_lab_1():
    records = rows_to_simple_records(make_rows(), updated_at=UPDATED_AT, worksheet="Lab Checkoffs")
    record = records[0]
    assert 'schema_version' not in record
    assert [standard['id'] for standard in record['standards']] == list(STANDARDS)
    s1 = record["standards"][0]
    assert [(item["id"], item["status"]) for item in s1["checkmarks"]] == [
        ("lab1-q1-2", "complete"),
        ("lab1-q3", "incomplete"),
        ("lab2-q1", "complete"),
    ]
    assert len(s1["checkmarks"][0]["requirements"]) == 3
    assert validate_manual_record(record) == []


def test_grouped_opportunity_rejects_missing_approved_headers():
    with pytest.raises(ValueError, match="incomplete or ambiguous"):
        rows_to_simple_records(
            [{"NetID": "abc123", "Lab 1 - Q1.3": True}],
            updated_at=UPDATED_AT, worksheet="Lab Checkoffs",
        )
    record = rows_to_simple_records(
        [make_rows()[0]], updated_at=UPDATED_AT, worksheet="Lab Checkoffs"
    )[0]
    record["standards"][0]["checkmarks"][0]["requirements"].pop()
    assert any("requirements is invalid" in error for error in validate_manual_record(record))


def test_grouped_checkmark_requires_every_recorded_requirement():
    record = rows_to_simple_records(make_rows()[1:], updated_at=UPDATED_AT, worksheet="Lab Checkoffs")[0]
    checkmark = record["standards"][0]["checkmarks"][0]
    assert checkmark["status"] == "incomplete"


def test_lab_3_maps_to_updated_handout_standards():
    rows = [{
        "NetID": "abc123",
        "Lab 3 - Q1": True,
        "Lab 3 - Q2.1": True,
        "Lab 3 - Q2.2": True,
        "Lab 3 - Q2.3": False,
        "Lab 3 - Q2.4": True,
        "Lab 3 - Q3": True,
    }]
    record = rows_to_simple_records(rows, updated_at=UPDATED_AT, worksheet="Lab Checkoffs")[0]
    assert [(item["id"], item["status"]) for item in record["standards"][1]["checkmarks"]] == [
        ("lab3-q1", "complete")
    ]
    assert [(item["id"], item["status"]) for item in record["standards"][2]["checkmarks"]] == [
        ("lab3-q2", "incomplete"), ("lab3-q3", "complete")
    ]


def test_lab_3_q2_accepts_the_approved_aggregate_header_alternative():
    record = rows_to_simple_records(
        [{"NetID": "abc123", "Lab 3 - Q2": True}],
        updated_at=UPDATED_AT, worksheet="Lab Checkoffs",
    )[0]
    assert record["standards"][2]["checkmarks"][0]["id"] == "lab3-q2"
    assert validate_manual_record(record) == []


def test_lab_4_maps_to_three_standards():
    rows = [{
        "NetID": "abc123",
        "Lab 4 - Q1": True,
        "Lab 4 - Q2": False,
        "Lab 4 - Q3": True,
    }]
    record = rows_to_simple_records(rows, updated_at=UPDATED_AT, worksheet="Lab Checkoffs")[0]
    mapped = {
        standard["id"]: [(item["id"], item["status"]) for item in standard["checkmarks"]]
        for standard in record["standards"]
    }
    assert mapped["S3"] == [("lab4-q1", "complete")]
    assert mapped["S4"] == [("lab4-q2", "incomplete")]
    assert mapped["S5"] == [("lab4-q3", "complete")]


def test_lab_5_maps_to_three_manual_only_standards():
    rows = [{
        "NetID": "abc123",
        "Lab 5 - Q1": True,
        "Lab 5 - Q2": False,
        "Lab 5 - Q3": True,
    }]
    record = rows_to_simple_records(rows, updated_at=UPDATED_AT, worksheet="Lab Checkoffs")[0]
    mapped = {
        standard["id"]: [(item["id"], item["status"]) for item in standard["checkmarks"]]
        for standard in record["standards"]
    }
    assert mapped["S3"] == [("lab5-q1", "complete")]
    assert mapped["S4"] == [("lab5-q2", "incomplete")]
    assert mapped["S5"] == [("lab5-q3", "complete")]


def test_lab_6_maps_to_s5_and_s6():
    rows = [{
        "NetID": "abc123",
        "Lab 6 - Q1": True,
        "Lab 6 - Q2": False,
    }]
    record = rows_to_simple_records(rows, updated_at=UPDATED_AT, worksheet="Lab Checkoffs")[0]
    mapped = {
        standard["id"]: [(item["id"], item["status"]) for item in standard["checkmarks"]]
        for standard in record["standards"]
    }
    assert mapped["S5"] == [("lab6-q1", "complete")]
    assert mapped["S6"] == [("lab6-q2", "incomplete")]


@pytest.mark.parametrize(
    "rows,message",
    [
        ([{"student": "abc123", "Lab 2 - Q1": "True"}], "exactly one"),
        ([{"NetID": "../abc", "Lab 2 - Q1": "True"}], "invalid Cornell NetID"),
        ([{"NetID": "abc123", "Lab 2 - Q1": "maybe"}], "True/False"),
        ([{"NetID": "ABC123", "Lab 2 - Q1": "True"}, {"NetID": "abc123", "Lab 2 - Q1": "False"}], "duplicate"),
        ([{"NetID": "abc123"}], "at least one"),
    ],
)
def test_wide_rows_reject_unsafe_or_ambiguous_input(rows, message):
    with pytest.raises(ValueError, match=message):
        rows_to_simple_records(rows, updated_at=UPDATED_AT, worksheet="Lab Checkoffs")


def test_unknown_columns_are_quarantined_in_sheet_order_without_reading_values():
    sentinel = object()
    rows = [{
        "NetID": "abc123",
        "Lab 10 - Q2": sentinel,
        "Lab 2 - Q1": True,
        "Lab 10 - Q1": "not a checkbox",
    }]
    record = rows_to_simple_records(rows, updated_at=UPDATED_AT, worksheet="Lab Checkoffs")[0]
    assert record["unmapped_columns"] == ["Lab 10 - Q2", "Lab 10 - Q1"]
    assert "not a checkbox" not in str(record)
    assert repr(sentinel) not in str(record)
    assert record["standards"][0]["checkmarks"][0]["id"] == "lab2-q1"
    assert validate_manual_record(record) == []


def test_approved_mapping_activates_strict_checkbox_parsing():
    header = "Lab 5 - Q1"
    original = list(COLUMN_MAPPINGS.items())
    COLUMN_MAPPINGS.pop(header)
    try:
        pending = rows_to_simple_records(
            [{"NetID": "abc123", header: "not yet a checkbox"}],
            updated_at=UPDATED_AT, worksheet="Lab Checkoffs",
        )[0]
        assert pending["unmapped_columns"] == [header]
    finally:
        COLUMN_MAPPINGS.clear()
        COLUMN_MAPPINGS.update(original)
    with pytest.raises(ValueError, match="True/False"):
        rows_to_simple_records(
            [{"NetID": "abc123", header: "not yet a checkbox"}],
            updated_at=UPDATED_AT, worksheet="Lab Checkoffs",
        )
    mapped = rows_to_simple_records(
        [{"NetID": "abc123", header: True}],
        updated_at=UPDATED_AT, worksheet="Lab Checkoffs",
    )[0]
    assert mapped["unmapped_columns"] == []
    assert mapped["standards"][2]["checkmarks"][0]["id"] == "lab5-q1"


def test_unmapped_metadata_rejects_duplicates_mapped_names_and_unsafe_headers():
    record = rows_to_simple_records(
        [{"NetID": "abc123", "Lab 10 - Q1": "ignored"}],
        updated_at=UPDATED_AT, worksheet="Lab Checkoffs",
    )[0]
    for value in (
        ["Lab 10 - Q1", "Lab 10 - Q1"],
        ["Lab 2 - Q1"],
        [""],
        ["unsafe\nheader"],
        ["unsafe\u202eheader"],
    ):
        invalid = {**record, "unmapped_columns": value}
        assert validate_manual_record(invalid)


def test_unsafe_or_excessive_sheet_headers_fail_closed():
    with pytest.raises(ValueError, match="unsafe checkoff header"):
        rows_to_simple_records(
            [{"NetID": "abc123", "unsafe\nheader": "ignored"}],
            updated_at=UPDATED_AT, worksheet="Lab Checkoffs",
        )
    too_wide = {"NetID": "abc123", **{f"Pending {index}": "" for index in range(702)}}
    with pytest.raises(ValueError, match="too many columns"):
        rows_to_simple_records([too_wide], updated_at=UPDATED_AT, worksheet="Lab Checkoffs")


def test_publisher_creates_exact_netid_authorization(tmp_path):
    records = published_records(make_rows()[:1])
    output = tmp_path / "students"
    paths = write_simple_release(records, output)
    student_dir = output / "abc123"
    assert paths == [student_dir / "checkoffs.json"]
    parent_rule = (output / ".htaccess").read_text()
    assert "Options -Indexes" in parent_rule
    assert "<RequireAny>" in parent_rule
    for staff_netid in STAFF_USERS:
        assert f"Require shib-user {staff_netid}" in parent_rule
    assert 'X-Robots-Tag "noindex, nofollow, noarchive"' in parent_rule
    staff_index = (output / "index.html").read_text()
    assert "Protected staff index" in staff_index
    assert staff_index.count('data-standard="S8/9"') == 1
    assert 'data-standard="S8"' not in staff_index
    assert 'data-standard="S9"' not in staff_index
    assert '<a href="./abc123/">abc123</a>' in staff_index
    assert "noindex, nofollow, noarchive" in staff_index
    assert (student_dir / "index.html").exists()
    rule = (student_dir / ".htaccess").read_text()
    assert "<RequireAny>" in rule
    assert "AuthMerging Off" in rule
    assert "Require shib-user abc123" in rule
    for staff_netid in STAFF_USERS:
        assert f"Require shib-user {staff_netid}" in rule
    # (Note from Ziv: we aren't using groups anymore because they don't seem to be working reliably.)
    assert "Require shib-attr groups" not in rule
    assert "valid-user" not in rule
    assert "EN-OR-or4580-students" not in rule
    assert "Options -Indexes" in rule
    assert 'private, no-store, max-age=0' in rule


def test_publisher_rejects_student_specific_unmapped_metadata(tmp_path):
    records = published_records(make_rows())
    records[1]["unmapped_columns"] = ["Lab 10 - Q1"]
    with pytest.raises(ValueError, match="disagree about unmapped"):
        write_simple_release(records, tmp_path / "students")
    assert not (tmp_path / "students").exists()


def test_new_release_removes_students_not_in_selected_batch(tmp_path):
    output = tmp_path / "students"
    records = published_records(make_rows())
    write_simple_release(records, output)
    assert (output / "xy99").exists()
    write_simple_release(records[:1], output)
    assert (output / "abc123").exists()
    assert not (output / "xy99").exists()


def test_invalid_batch_does_not_replace_previous_release(tmp_path):
    output = tmp_path / "students"
    valid = published_records(make_rows()[:1])
    write_simple_release(valid, output)
    invalid = [{**valid[0], "schema_version": 999}]
    with pytest.raises(ValueError, match="invalid simple records"):
        write_simple_release(invalid, output)
    assert (output / "abc123" / "checkoffs.json").exists()


@pytest.mark.parametrize('add_version', [False, True])
def test_publisher_rejects_unmerged_sheet_records(tmp_path, add_version):
    records = rows_to_simple_records(make_rows(), updated_at=UPDATED_AT, worksheet="Lab Checkoffs")
    if add_version:
        for record in records:
            record['schema_version'] = SCHEMA_VERSION
    with pytest.raises(ValueError, match="invalid simple records"):
        write_simple_release(records, tmp_path / 'students')
    assert not (tmp_path / 'students').exists()


def test_frontend_renders_mapped_text_without_inner_html():
    script = Path("static/simple-dashboard.js").read_text()
    assert ".textContent = standard.name" not in script  # rendered via the safe make() helper
    assert "element.textContent = text" in script
    assert "innerHTML" not in script


def test_flat_styles_and_static_shiny_marks_are_shared():
    simple = Path("static/simple-style.css").read_text()
    full = Path("static/style.css").read_text()
    assert "border-radius: 0 !important" in simple
    shared = Path("static/checkmarks.css").read_text()
    assert '@import url("checkmarks.css")' in simple
    assert '@import url("checkmarks.css")' in full
    assert "animation:" not in shared
    assert "@keyframes" not in shared


def test_retained_previous_release_supports_manual_rollback(tmp_path):
    output = tmp_path / "students"
    records = published_records(make_rows())
    write_simple_release(records, output, retain_previous=True)
    write_simple_release(records[:1], output, retain_previous=True)
    previous = tmp_path / ".students-previous"
    assert (output / "abc123").exists()
    assert not (output / "xy99").exists()
    assert (previous / "xy99" / "checkoffs.json").exists()


def test_generated_staff_access_is_narrow_and_consistent(tmp_path):
    records = published_records(make_rows())
    output = tmp_path / "students"
    write_simple_release(records, output)
    for netid in ("abc123", "xy99"):
        rule = (output / netid / ".htaccess").read_text()
        assert rule.count("<RequireAny>") == 1
        for staff_netid in STAFF_USERS:
            assert rule.count(f"Require shib-user {staff_netid}") == 1
        assert "Require shib-attr groups" not in rule
        assert f"Require shib-user {netid}" in rule
        assert "Require valid-user" not in rule


def test_authorization_only_update_does_not_touch_dashboard_data(tmp_path):
    records = published_records(make_rows())
    output = tmp_path / "students"
    paths = write_simple_release(records, output)
    before_json = {path: path.read_bytes() for path in paths}
    before_html = {
        student_dir.name: (student_dir / "index.html").read_bytes()
        for student_dir in output.iterdir() if student_dir.is_dir()
    }

    written = update_authorization_files(output)

    assert len(written) == len(records) + 1
    staff_index = (output / "index.html").read_text()
    assert 'data-page="exam3" aria-disabled="true"' in staff_index
    assert 'data-page="exam_retry" aria-disabled="true"' in staff_index
    for record in records:
        netid = record["student"]["netid"]
        assert f'<a href="./{netid}/">{netid}</a>' in staff_index
    assert {path: path.read_bytes() for path in paths} == before_json
    assert {
        student_dir.name: (student_dir / "index.html").read_bytes()
        for student_dir in output.iterdir() if student_dir.is_dir()
    } == before_html
    for path in written:
        rule = path.read_text()
        for staff_netid in STAFF_USERS:
            assert f"Require shib-user {staff_netid}" in rule
        assert "Require valid-user" not in rule


def test_authorization_only_update_rejects_unsafe_directory_before_writing(tmp_path):
    output = tmp_path / "students"
    records = published_records(make_rows()[:1])
    write_simple_release(records, output)
    original = (output / "abc123" / ".htaccess").read_text()
    (output / "not-a-netid").mkdir()
    with pytest.raises(ValueError, match="unsafe directory"):
        update_authorization_files(output)
    assert (output / "abc123" / ".htaccess").read_text() == original


def test_staff_index_renderer_rejects_unsafe_or_duplicate_netids():
    with pytest.raises(ValueError, match="validated Cornell NetIDs"):
        render_staff_index(["../unsafe"])
    with pytest.raises(ValueError, match="unique"):
        render_staff_index(["abc123", "abc123"])


def test_staff_roster_filters_only_index_and_escapes_fields(tmp_path, monkeypatch):
    roster = tmp_path / 'names.csv'
    roster.write_text('First Name,NetID,Campus & Section,Last Name\n<Alice>,abc123,<5581>,"O""Brien"\nOther,zz123,4580,Student\n')
    monkeypatch.setattr('sync.staff_roster.STAFF_ROSTER_PATH', roster)
    output = tmp_path / 'students'
    paths = write_simple_release(published_records(make_rows()), output)
    student_html = output / 'abc123' / 'index.html'
    before = {path: path.read_bytes() for path in [*paths, student_html]}
    assert all(b'<5581>' not in contents and b'&lt;5581&gt;' not in contents for contents in before.values())
    assert '>Campus &amp; Section</th>' in (output / 'index.html').read_text()
    update_authorization_files(output)
    index = (output / 'index.html').read_text()
    assert '&lt;Alice&gt;' in index and 'O&quot;Brien' in index
    assert 'data-sort="roster0" data-roster-column>First Name</th>' in index
    assert 'data-sort="roster1" data-roster-column>Campus &amp; Section</th>' in index
    assert 'data-sort="roster2" data-roster-column>Last Name</th>' in index
    assert '<td class="staff-roster-value">&lt;5581&gt;</td>' in index
    assert '>Class</th>' not in index
    assert 'data-netid="abc123"' in index
    assert 'data-netid="xy99"' not in index
    assert 'data-netid="zz123"' not in index
    assert {path: path.read_bytes() for path in before} == before
    assert (output / 'xy99' / 'index.html').exists()
    assert (output / 'xy99' / '.htaccess').exists()
    roster.write_text('NetID,First Name,Last Name\n')
    update_authorization_files(output)
    index = (output / 'index.html').read_text()
    assert 'data-netid=' not in index
    assert '>Campus &amp; Section</th>' not in index
    assert '>First Name</th>' in index
    assert {path: path.read_bytes() for path in before} == before
