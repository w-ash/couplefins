"""Within v1 the ext contract only grows: the snapshot's every path, method,
parameter, and response field is still there, with its type."""

import json

from tests.contract.ext_contract import SNAPSHOT, current_subset, non_additive_changes


def test_ext_v1_changes_are_additive() -> None:
    problems = non_additive_changes(json.loads(SNAPSHOT.read_text()), current_subset())
    assert not problems, (
        "Non-additive change to /api/ext/v1 (a v1 change may only add):\n"
        + "\n".join(problems)
    )
