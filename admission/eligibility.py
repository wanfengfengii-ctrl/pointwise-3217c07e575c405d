from collections.abc import Iterable
import sqlite3

from admission.matching import match_independent_observations
from correction.store import reserved_occurrences
from draft.lines import lines_in_script_order
from issue.claims import claimed_occurrences
from review.candidates import list_candidates


def build_eligible_relation(
    db: sqlite3.Connection, revision: int, line_ids: Iterable[str], used=None
) -> dict[str, tuple[str, ...]]:
    requested = set(line_ids)
    if used is None:
        used = claimed_occurrences(db, revision) | reserved_occurrences(db, revision)
    used = frozenset(used)
    ordered = [line.line_id for line in lines_in_script_order(db, revision) if line.line_id in requested]
    if len(ordered) != len(requested):
        raise ValueError("All requested lines must belong to the supplied frozen revision")
    return {
        line_id: tuple(
            candidate.occurrence for candidate in list_candidates(db, revision, line_id)
            if candidate.occurrence not in used
        )
        for line_id in ordered
    }


def find_fulfillable_assignment(
    db: sqlite3.Connection, revision: int, line_ids: Iterable[str], used=None
) -> dict[str, str] | None:
    relation = build_eligible_relation(db, revision, line_ids, used)
    return match_independent_observations(relation)
