"""Rebuild protected dashboards from saved data with updated exam visibility."""
from scripts._local_exam_visibility import set_visibility


def main() -> None:
    set_visibility('retry')


if __name__ == '__main__':
    main()
