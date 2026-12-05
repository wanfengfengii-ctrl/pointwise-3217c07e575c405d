import sqlite3

from contracts import object_fields, text
from draft.clips import insert_clip_references, validate_clip_references
from draft.lines import insert_lines, validate_line_order
from draft.revisions import insert_frozen_revision


def freeze_revision(db: sqlite3.Connection, payload: dict) -> dict:
    request = object_fields(payload, "freeze", "title", "lines", "clips")
    title = text(request["title"], "title", 256)
    lines = validate_line_order(request["lines"])
    clips = validate_clip_references(request["clips"], {line.line_id for line in lines})

    revision = insert_frozen_revision(db, title).revision
    insert_lines(db, revision, lines)
    insert_clip_references(db, revision, clips)
    return {
        "revision": revision,
        "clips": [{"revision": revision, "clip_id": clip.clip_id} for clip in clips],
    }
