"""Rebuild protected dashboards from private collected records without source reads."""
from __future__ import annotations

import argparse
from pathlib import Path

from sync.exam_publication import load_publication_state, review_visibility, visible_records, write_publication_state
from sync.local_grades import LOCAL_EXAMS
from sync.simple_generate import write_simple_release


def set_visibility(exam: int | str) -> None:
    from scripts.refresh_combined_dashboard import _acquire_lock, _require_private_state

    stem, name = LOCAL_EXAMS[exam]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("visibility", choices=("on", "off"))
    parser.add_argument("state", type=Path)
    parser.add_argument("--lock-file", type=Path, required=True, help="same lock used by scheduled refresh")
    parser.add_argument("output", type=Path, help="protected students directory")
    args = parser.parse_args()
    handle = None
    try:
        _require_private_state(args.state, args.output, args.output.parent)
        _require_private_state(args.lock_file, args.output, args.output.parent)
        if args.state.resolve() == args.lock_file.resolve():
            raise ValueError("publication state and lock must be different paths")
        handle = _acquire_lock(args.lock_file)
        state = load_publication_state(args.state)
        if state is None:
            raise ValueError("No collected dashboard state. Run the scheduled refresh first.")
        state[f'{stem}_visible'] = args.visibility == 'on'
        write_publication_state(args.state, state)
        paths = write_simple_release(visible_records(state["records"], state["visible"]), args.output, retain_previous=False,
                                     **review_visibility(state))
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        parser.error(str(error))
    finally:
        if handle is not None:
            handle.close()
    print(f"{name} visibility {args.visibility}. Rebuilt {len(paths)} protected dashboards "
          f"from data collected at {state['collected_at']} without reading external sources.")
