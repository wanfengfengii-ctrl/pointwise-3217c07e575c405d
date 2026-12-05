from collections import deque
from collections.abc import Mapping, Sequence


def match_independent_observations(relation: Mapping[str, Sequence[str]]) -> dict[str, str] | None:
    """Find a complete assignment in the supplied line and occurrence order."""
    by_line: dict[str, str] = {}
    by_occurrence: dict[str, str] = {}
    for start in relation:
        queue = deque([start])
        seen_lines = {start}
        predecessor: dict[str, str] = {}
        free = None

        # An occupied observation can lead to another candidate for its owner.
        while queue and free is None:
            line = queue.popleft()
            for occurrence in relation[line]:
                if occurrence in predecessor:
                    continue
                predecessor[occurrence] = line
                owner = by_occurrence.get(occurrence)
                if owner is None:
                    free = occurrence
                    break
                if owner not in seen_lines:
                    seen_lines.add(owner)
                    queue.append(owner)

        if free is None:
            return None
        while free is not None:
            line = predecessor[free]
            previous = by_line.get(line)
            by_line[line] = free
            by_occurrence[free] = line
            free = previous
    return by_line
