"""Remove activated Lab 10 pending headers from private saved publication state.

Run with the timer stopped and no active refresh. Use a new private output,
install it after backup, then refresh to collect actual Lab 10 checkoffs.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path

from sync.checkoff_mappings import LAB10_OTHERS_HEADERS
from sync.exam_publication import _validate_state, write_publication_state

ACTIVATED_HEADERS = {'Lab 10 - S8', 'Lab 10 - S9', *LAB10_OTHERS_HEADERS}


def migrate_lab10_state(state: dict) -> dict:
    migrated = deepcopy(state)
    records = migrated.get("records")
    if not isinstance(records, list) or not records:
        raise ValueError("publication state requires records")
    # Validate everything else before changing metadata. Never infer marks from
    # quarantined columns: their raw cell values were never saved.
    for record in records:
        if not isinstance(record.get("unmapped_columns"), list):
            raise ValueError("unmapped_columns must be a list")
        record["unmapped_columns"] = [
            header for header in record["unmapped_columns"]
            if header not in ACTIVATED_HEADERS
        ]
    _validate_state(migrated)
    return migrated


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.source.is_symlink() or args.output.exists() or args.output.is_symlink():
            raise ValueError("use a real source and a new separate output path")
        if args.output.resolve().is_relative_to(Path("/var/www").resolve()):
            raise ValueError("migration output must not be under the web root")
        state = migrate_lab10_state(json.loads(args.source.read_text()))
        write_publication_state(args.output, state)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(str(error))
    print("Migrated private state; visibility preserved. Run a full refresh to collect Lab 10.")


if __name__ == "__main__":
    main()
