from dataclasses import dataclass
import sqlite3

from contracts import BusinessError, array, boolean, identifier, object_fields, text


@dataclass(frozen=True)
class ScriptLine:
    line_id: str
    position: int
    text: str
    required: bool


def initialize_lines(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS script_lines (
            revision INTEGER NOT NULL REFERENCES revisions(revision),
            line_id TEXT NOT NULL,
            position INTEGER NOT NULL CHECK (position > 0),
            text TEXT NOT NULL,
            required INTEGER NOT NULL CHECK (required IN (0, 1)),
            PRIMARY KEY (revision, line_id),
            UNIQUE (revision, position)
        )
    ''')


def validate_line_order(raw_lines) -> tuple[ScriptLine, ...]:
    lines = []
    seen = set()
    for position, item in enumerate(array(raw_lines, "lines", nonempty=True), start=1):
        item = object_fields(item, "line", "line_id", "position", "text", "required")
        line_id = identifier(item["line_id"], "line_id")
        if line_id in seen:
            raise BusinessError(400, "duplicate_line", line_id=line_id)
        if type(item["position"]) is not int or item["position"] != position:
            raise BusinessError(400, "invalid_line_order", line_id=line_id, expected_position=position)
        lines.append(ScriptLine(
            line_id, position, text(item["text"], "text"), boolean(item["required"], "required")
        ))
        seen.add(line_id)
    return tuple(lines)


def insert_lines(db: sqlite3.Connection, revision: int, lines: tuple[ScriptLine, ...]) -> None:
    db.executemany('''
        INSERT INTO script_lines (revision, line_id, position, text, required)
        VALUES (?, ?, ?, ?, ?)
    ''', ((revision, line.line_id, line.position, line.text, line.required) for line in lines))


def _read_line(row: sqlite3.Row) -> ScriptLine:
    return ScriptLine(row["line_id"], row["position"], row["text"], bool(row["required"]))


def require_line(db: sqlite3.Connection, revision: int, line_id: str) -> ScriptLine:
    row = db.execute('''
        SELECT line_id, position, text, required
        FROM script_lines WHERE revision = ? AND line_id = ?
    ''', (revision, line_id)).fetchone()
    if row is None:
        raise BusinessError(404, "line_not_found", revision=revision, line_id=line_id)
    return _read_line(row)


def lines_in_script_order(db: sqlite3.Connection, revision: int) -> tuple[ScriptLine, ...]:
    rows = db.execute('''
        SELECT line_id, position, text, required
        FROM script_lines WHERE revision = ? ORDER BY position
    ''', (revision,))
    return tuple(_read_line(row) for row in rows)
