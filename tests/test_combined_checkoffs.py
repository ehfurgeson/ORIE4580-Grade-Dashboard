import json
from pathlib import Path

import pytest

from sync.combined_checkoffs import merge_checkoffs_with_autograders, validate_combined_record
from sync.checkoff_mappings import AUTOGRADER_OPPORTUNITY_IDS, COLUMN_MAPPINGS, OPPORTUNITY_IDS
from sync.simple_checkoffs import rows_to_simple_records
from sync.simple_generate import write_simple_release


NOW = "2026-09-23T18:00:00Z"


def google_record(*, first=True, second=True, third=True, q3=True):
    rows = [{
        "NetID": "abc123",
        "Lab 1 - Q1.3": first,
        "Lab 1 - Q2.3": second,
        "Lab 1 - Q2.4": third,
        "Lab 1 - Q3": q3,
    }]
    return rows_to_simple_records(rows, updated_at=NOW, worksheet="Lab Checkoffs")[0]


def google_q1_only_record():
    rows = [{
        "NetID": "abc123",
        "Lab 1 - Q1.3": True,
        "Lab 1 - Q2.3": True,
        "Lab 1 - Q2.4": True,
    }]
    return rows_to_simple_records(rows, updated_at=NOW, worksheet="Lab Checkoffs")[0]


def snapshot(status="passed", *, include_student=True):
    return {
        "schema_version": 1,
        "source": "gradescope_unofficial_read_only",
        "course_id": 1379687,
        "generated_at": "2026-09-23T18:05:00Z",
        "assignments": [{
            "assignment_id": 8532000,
            "opportunity_id": "lab1-q1-2",
            "contract_version": "lab1-q1-2-v1",
            "expected_score": "3",
            "expected_test_count": 3,
            "expected_test_maxima": ["1", "1", "1"],
            "title_mapping_override": False,
        }],
        "students": ([{
            "netid": "abc123",
            "autograders": [{
                "opportunity_id": "lab1-q1-2",
                "status": status,
                "pass_evidence": "current_history" if status == "passed" else None,
                "submissions_observed": 2,
                "submissions_checked": 2,
            }],
        }] if include_student else [{
            "netid": "xy99",
            "autograders": [{
                "opportunity_id": "lab1-q1-2",
                "status": status,
                "pass_evidence": "current_history" if status == "passed" else None,
                "submissions_observed": 1,
                "submissions_checked": 1,
            }],
        }]),
        "unmatched_members": 0,
    }


def find_checkmark(record, opportunity_id):
    return next(
        checkmark
        for standard in record["standards"]
        for checkmark in standard["checkmarks"]
        if checkmark["id"] == opportunity_id
    )


def test_both_manual_and_autograder_are_required_for_green_checkmark():
    complete = merge_checkoffs_with_autograders(
        [google_record()], snapshot("passed"), allow_unconfigured=True
    )[0]
    checkmark = find_checkmark(complete, "lab1-q1-2")
    assert checkmark["status"] == "complete"
    assert [(item["id"], item["status"]) for item in checkmark["requirements"]] == [
        ("manual", "complete"), ("autograder", "passed")
    ]

    manual_missing = merge_checkoffs_with_autograders(
        [google_record(second=False)], snapshot("passed"), allow_unconfigured=True
    )[0]
    assert find_checkmark(manual_missing, "lab1-q1-2")["status"] == "incomplete"

    autograder_missing = merge_checkoffs_with_autograders(
        [google_record()], snapshot("failed"), allow_unconfigured=True
    )[0]
    assert find_checkmark(autograder_missing, "lab1-q1-2")["status"] == "incomplete"


def test_lab_1_group_keeps_three_sheet_details_under_one_manual_requirement():
    record = merge_checkoffs_with_autograders(
        [google_record()], snapshot(), allow_unconfigured=True
    )[0]
    manual = find_checkmark(record, "lab1-q1-2")["requirements"][0]
    assert manual["label"] == "Manual checkoff"
    assert len(manual["details"]) == 3


def test_unconfigured_opportunity_is_visible_and_never_earned():
    record = merge_checkoffs_with_autograders(
        [google_record()], snapshot(), allow_unconfigured=True
    )[0]
    q3 = find_checkmark(record, "lab1-q3")
    assert q3["requirements"][1]["status"] == "not_configured"
    assert q3["status"] == "incomplete"


def test_unmapped_columns_survive_merge_and_publication_without_marks_or_gradescope_rules(tmp_path):
    row = {
        "NetID": "abc123",
        "Lab 1 - Q1.3": True,
        "Lab 1 - Q2.3": True,
        "Lab 1 - Q2.4": True,
        "Lab 10 - Q1": "not a checkbox",
    }
    google = rows_to_simple_records([row], updated_at=NOW, worksheet="Lab Checkoffs")[0]
    record = merge_checkoffs_with_autograders([google], snapshot())[0]
    assert record["unmapped_columns"] == ["Lab 10 - Q1"]
    assert find_checkmark(record, "lab1-q1-2")["status"] == "complete"
    assert all(
        item["id"] != "Lab 10 - Q1"
        for standard in record["standards"] for item in standard["checkmarks"]
    )
    assert validate_combined_record(record) == []
    [path] = write_simple_release([record], tmp_path / "students")
    assert json.loads(path.read_text())["unmapped_columns"] == ["Lab 10 - Q1"]


def test_only_unmapped_combined_record_schema_validates_with_all_standards():
    record = merge_checkoffs_with_autograders(
        [google_record()], snapshot(), allow_unconfigured=True
    )[0]
    record["unmapped_columns"] = ["Lab 10 - Q1"]
    for standard in record["standards"]:
        standard["checkmarks"] = []
    assert validate_combined_record(record) == []


def test_combined_validator_rejects_mapped_pending_name_and_mapping_tampering():
    record = merge_checkoffs_with_autograders(
        [google_record()], snapshot(), allow_unconfigured=True
    )[0]
    record["unmapped_columns"] = ["Lab 1 - Q1.3"]
    assert any("mapped header" in error for error in validate_combined_record(record))
    record["unmapped_columns"] = []
    find_checkmark(record, "lab1-q1-2")["label"] = "Unapproved label"
    assert any("approved mapping" in error for error in validate_combined_record(record))

    grouped = merge_checkoffs_with_autograders(
        [google_record()], snapshot(), allow_unconfigured=True
    )[0]
    find_checkmark(grouped, "lab1-q1-2")["requirements"][0]["details"].pop()
    assert any("details are invalid" in error for error in validate_combined_record(grouped))


def test_strict_merge_rejects_missing_assignment_or_student_mapping():
    with pytest.raises(ValueError, match="missing Gradescope assignment mappings"):
        merge_checkoffs_with_autograders([google_record()], snapshot())
    with pytest.raises(ValueError, match="missing from the Gradescope snapshot"):
        merge_checkoffs_with_autograders(
            [google_q1_only_record()], snapshot(include_student=False), allow_unconfigured=False
        )


def test_lab_4_q1_is_manual_only_and_strict_merge_does_not_require_an_assignment():
    row = {
        "NetID": "abc123",
        "Lab 1 - Q1.3": True,
        "Lab 1 - Q2.3": True,
        "Lab 1 - Q2.4": True,
        "Lab 4 - Q1": True,
    }
    google = rows_to_simple_records([row], updated_at=NOW, worksheet="Lab Checkoffs")[0]
    record = merge_checkoffs_with_autograders([google], snapshot())[0]
    q1 = find_checkmark(record, "lab4-q1")
    assert q1["status"] == "complete"
    assert [(item["id"], item["status"]) for item in q1["requirements"]] == [
        ("manual", "complete")
    ]
    assert validate_combined_record(record) == []


def test_lab_5_questions_are_manual_only_in_the_combined_record():
    row = {
        "NetID": "abc123",
        "Lab 1 - Q1.3": True,
        "Lab 1 - Q2.3": True,
        "Lab 1 - Q2.4": True,
        "Lab 5 - Q1": True,
        "Lab 5 - Q2": False,
        "Lab 5 - Q3": True,
    }
    google = rows_to_simple_records([row], updated_at=NOW, worksheet="Lab Checkoffs")[0]
    record = merge_checkoffs_with_autograders([google], snapshot())[0]
    for opportunity_id, expected_status in (
        ("lab5-q1", "complete"),
        ("lab5-q2", "incomplete"),
        ("lab5-q3", "complete"),
    ):
        checkmark = find_checkmark(record, opportunity_id)
        assert checkmark["status"] == expected_status
        assert [item["id"] for item in checkmark["requirements"]] == ["manual"]
    assert validate_combined_record(record) == []


def lab_6_snapshot(q1_status="passed", q2_status="passed"):
    """A strict snapshot that configures both Lab 6 autograded opportunities."""
    configured = snapshot()
    contracts = {
        "lab6-q1": (8900231, "2", 2, ["1", "1"]),
        "lab6-q2": (8900234, "1", 1, ["1"]),
    }
    for opportunity_id, status in (("lab6-q1", q1_status), ("lab6-q2", q2_status)):
        assignment_id, score, test_count, maxima = contracts[opportunity_id]
        configured["assignments"].append({
            "assignment_id": assignment_id,
            "opportunity_id": opportunity_id,
            "contract_version": f"{opportunity_id}-v1",
            "expected_score": score,
            "expected_test_count": test_count,
            "expected_test_maxima": maxima,
            "title_mapping_override": False,
        })
        configured["students"][0]["autograders"].append({
            "opportunity_id": opportunity_id,
            "status": status,
            "pass_evidence": "current_history" if status == "passed" else None,
            "submissions_observed": 1,
            "submissions_checked": 1,
        })
    return configured


def test_lab_6_questions_require_both_the_checkoff_and_the_autograder():
    row = {
        "NetID": "abc123",
        "Lab 1 - Q1.3": True,
        "Lab 1 - Q2.3": True,
        "Lab 1 - Q2.4": True,
        "Lab 6 - Q1": True,
        "Lab 6 - Q2": True,
    }
    google = rows_to_simple_records([row], updated_at=NOW, worksheet="Lab Checkoffs")[0]
    record = merge_checkoffs_with_autograders([google], lab_6_snapshot())[0]
    for opportunity_id in ("lab6-q1", "lab6-q2"):
        checkmark = find_checkmark(record, opportunity_id)
        assert [(item["id"], item["status"]) for item in checkmark["requirements"]] == [
            ("manual", "complete"), ("autograder", "passed")
        ]
        assert checkmark["status"] == "complete"
    assert validate_combined_record(record) == []

    failed = merge_checkoffs_with_autograders(
        [google], lab_6_snapshot(q2_status="failed")
    )[0]
    assert find_checkmark(failed, "lab6-q2")["status"] == "incomplete"
    assert find_checkmark(failed, "lab6-q1")["status"] == "complete"

    without_checkoff = merge_checkoffs_with_autograders(
        [rows_to_simple_records(
            [{**row, "Lab 6 - Q1": False}], updated_at=NOW, worksheet="Lab Checkoffs"
        )[0]],
        lab_6_snapshot(),
    )[0]
    assert find_checkmark(without_checkoff, "lab6-q1")["status"] == "incomplete"


def test_manual_only_opportunity_rejects_an_autograder_mapping():
    configured = snapshot()
    configured["assignments"][0]["opportunity_id"] = "lab4-q1"
    configured["students"][0]["autograders"][0]["opportunity_id"] = "lab4-q1"
    row = {"NetID": "abc123", "Lab 4 - Q1": True}
    google = rows_to_simple_records([row], updated_at=NOW, worksheet="Lab Checkoffs")[0]
    with pytest.raises(ValueError, match="manual-only"):
        merge_checkoffs_with_autograders([google], configured)


def test_combined_schema_validation_and_publisher(tmp_path):
    record = merge_checkoffs_with_autograders(
        [google_record()], snapshot(), allow_unconfigured=True
    )[0]
    assert record['schema_version'] == 6
    assert validate_combined_record(record) == []
    paths = write_simple_release([record], tmp_path / "students")
    assert len(paths) == 1
    saved = json.loads(paths[0].read_text())
    assert saved['schema_version'] == 6
    assert saved['unmapped_columns'] == []


def test_tampered_combined_status_fails_validation():
    record = merge_checkoffs_with_autograders(
        [google_record()], snapshot(), allow_unconfigured=True
    )[0]
    find_checkmark(record, "lab1-q1-2")["status"] = "incomplete"
    assert any("does not match" in error for error in validate_combined_record(record))


def test_combined_validator_returns_errors_for_unhashable_malformed_fields():
    record = merge_checkoffs_with_autograders(
        [google_record()], snapshot(), allow_unconfigured=True
    )[0]
    find_checkmark(record, "lab1-q1-2")["kind"] = []
    assert validate_combined_record(record)


def test_frontend_displays_both_requirement_sources_safely():
    script = Path("static/simple-dashboard.js").read_text()
    assert "Manual checkoff" not in script  # label comes from validated JSON
    assert "Autograder error" in script
    assert "Not connected yet" in script
    assert "innerHTML" not in script


def test_strict_merge_covers_every_configured_lab_opportunity():
    row = {'NetID': 'abc123', **dict.fromkeys(COLUMN_MAPPINGS, True),
           'Lab 10 - Others': 'S1 S2 S3 S4 S5 S6 S7'}
    record = rows_to_simple_records([row], updated_at=NOW, worksheet="Lab Checkoffs")[0]
    opportunities = sorted(AUTOGRADER_OPPORTUNITY_IDS)
    full_snapshot = {
        "schema_version": 1,
        "source": "gradescope_unofficial_read_only",
        "course_id": 1379687,
        "generated_at": "2026-09-23T18:05:00Z",
        "assignments": [
            {
                "assignment_id": 9000000 + index,
                "opportunity_id": opportunity,
                "contract_version": f"{opportunity}-v1",
                "expected_score": "1",
                "expected_test_count": 1,
                "expected_test_maxima": ["1"],
                "title_mapping_override": False,
            }
            for index, opportunity in enumerate(opportunities)
        ],
        "students": [{
            "netid": "abc123",
            "autograders": [
                {
                    "opportunity_id": opportunity,
                    "status": "passed",
                    "pass_evidence": "current_history",
                    "submissions_observed": 1,
                    "submissions_checked": 1,
                }
                for opportunity in opportunities
            ],
        }],
        "unmatched_members": 0,
    }
    merged = merge_checkoffs_with_autograders([record], full_snapshot)[0]
    checkmarks = [item for standard in merged["standards"] for item in standard["checkmarks"]]
    assert {item["id"] for item in checkmarks} == OPPORTUNITY_IDS
    assert all(item["status"] == "complete" for item in checkmarks)
    assert validate_combined_record(merged) == []


def test_bounded_missing_gradescope_student_gets_not_found_without_a_mark():
    record = merge_checkoffs_with_autograders(
        [google_q1_only_record()],
        snapshot(include_student=False),
        allow_missing_students=True,
    )[0]
    checkmark = find_checkmark(record, "lab1-q1-2")
    assert checkmark["requirements"][1]["status"] == "not_found"
    assert checkmark["status"] == "incomplete"
