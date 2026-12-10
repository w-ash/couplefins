from src.application.use_cases.work.checks import (
    Manifest,
    TrackerChecks,
    compare_with_manifest,
)


def _checks(**changes: object) -> TrackerChecks:
    fields: dict[str, object] = {
        "counts": {"task": {"open": 3}, "project": {"open": 1}},
        "links": (("W-2", "W-3"),),
        "loops": (),
        "unplaced": (),
        "unowned": (),
        "former_ids": {"AC-1": "W-2"},
    }
    fields.update(changes)
    return TrackerChecks(**fields)  # type: ignore[arg-type]


MANIFEST = Manifest(
    counts={"task": {"open": 3}, "project": {"open": 1}}, links=1, former_ids=1
)


def test_matching_tracker_has_no_problems() -> None:
    assert compare_with_manifest(_checks(), MANIFEST) == []


def test_each_difference_is_named() -> None:
    checks = _checks(
        counts={"task": {"open": 2}, "project": {"open": 1}, "decision": {"open": 1}},
        links=(),
        loops=(("W-1", "W-2"),),
        unowned=("W-9",),
    )
    assert compare_with_manifest(checks, MANIFEST) == [
        "decision open: 1 in the tracker, 0 in the manifest",
        "task open: 2 in the tracker, 3 in the manifest",
        "links: 0 in the tracker, 1 in the manifest",
        "loop: W-1 -> W-2",
        "no owner: W-9",
    ]
