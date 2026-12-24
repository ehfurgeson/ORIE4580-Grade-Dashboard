"""Private collected records and independent exam visibility flags."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import json
import os
from pathlib import Path
import tempfile

from .combined_checkoffs import validate_combined_record
from .gradescope_exam2 import EXAM2_OPPORTUNITIES
from .local_grades import LOCAL_EXAMS

_EXAM2_IDS = {item["id"] for item in EXAM2_OPPORTUNITIES}
_REVIEW_FLAGS = {f'{stem}_visible': name for stem, name in LOCAL_EXAMS.values()}


def review_visibility(state: dict) -> dict[str, bool]:
    """Keep every local exam hidden until explicitly released, including on older installations."""
    return {key: state.get(key, False) for key in _REVIEW_FLAGS}


def _validate_state(state: dict) -> None:
    required = {'schema_version', 'visible', 'collected_at', 'records'}
    if (not isinstance(state, dict) or set(state) - _REVIEW_FLAGS.keys() != required
            or type(state.get('schema_version')) is not int or state['schema_version'] != 1):
        raise ValueError("invalid exam publication state schema")
    for key, name in _REVIEW_FLAGS.items():
        if type(state.get(key, False)) is not bool:
            raise ValueError(f"{name} visibility must be a boolean")
    if type(state.get("visible")) is not bool:
        raise ValueError("Exam 2 visibility must be a boolean")
    if not isinstance(state.get("collected_at"), str) or not state["collected_at"]:
        raise ValueError("Exam publication state requires a collection timestamp")
    try:
        timestamp = datetime.fromisoformat(state["collected_at"].replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            raise ValueError("missing timezone")
    except ValueError as error:
        raise ValueError("invalid exam collection timestamp") from error
    records = state.get("records")
    if not isinstance(records, list) or not records:
        raise ValueError("Exam publication state requires collected records")
    seen = set()
    metadata = None
    for record in records:
        errors = validate_combined_record(record)
        if errors:
            raise ValueError("invalid collected dashboard: " + "; ".join(errors))
        netid = record["student"]["netid"]
        if netid in seen:
            raise ValueError("duplicate student in exam publication state")
        seen.add(netid)
        current_metadata = (record.get("updated_at"), record.get("worksheet"), record.get("unmapped_columns"))
        if metadata is None:
            metadata = current_metadata
        elif current_metadata != metadata:
            raise ValueError("collected records disagree about metadata")
        ids = {mark["id"] for standard in record["standards"] for mark in standard["checkmarks"]}
        if not _EXAM2_IDS <= ids:
            raise ValueError("Exam 2 state requires all collected Exam 2 opportunities")


def load_publication_state(path: str | Path) -> dict | None:
    """Read under the shared refresh lock; a missing state means visibility OFF."""
    path = Path(path)
    if path.is_symlink():
        raise ValueError("Exam publication state must not be a symlink")
    if not path.exists():
        return None
    state = json.loads(path.read_text(encoding="utf-8"))
    _validate_state(state)
    return state


def write_publication_state(path: str | Path, state: dict) -> None:
    """Atomically save private records; caller holds the shared refresh lock."""
    _validate_state(state)
    path = Path(path)
    if path.is_symlink():
        raise ValueError("Exam publication state must not be a symlink")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(state, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def visible_records(records: list[dict], visible: bool) -> list[dict]:
    """Filter only Exam 2; never mutate the full private collection."""
    public = deepcopy(records)
    if not visible:
        for record in public:
            for standard in record["standards"]:
                standard["checkmarks"] = [mark for mark in standard["checkmarks"] if mark["id"] not in _EXAM2_IDS]
    return public
