from dataclasses import dataclass
import json
import sqlite3

from contracts import BusinessError, array, boolean, identifier, object_fields, text, unique_identifiers


@dataclass(frozen=True)
class ClipReference:
    clip_id: str
    source: str
    available: bool
    line_ids: tuple[str, ...]


def initialize_clips(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS clips (
            revision INTEGER NOT NULL REFERENCES revisions(revision),
            clip_id TEXT NOT NULL,
            source TEXT NOT NULL,
            available INTEGER NOT NULL CHECK (available IN (0, 1)),
            allowed_lines TEXT NOT NULL,
            PRIMARY KEY (revision, clip_id)
        )
    ''')


def validate_clip_references(raw_clips, known_lines: set[str]) -> tuple[ClipReference, ...]:
    clips = []
    seen = set()
    for item in array(raw_clips, "clips"):
        item = object_fields(item, "clip", "clip_id", "source", "available", "line_ids")
        clip_id = identifier(item["clip_id"], "clip_id")
        if clip_id in seen:
            raise BusinessError(400, "duplicate_clip", clip_id=clip_id)
        allowed = unique_identifiers(item["line_ids"], "clip.line_ids")
        unknown = [line_id for line_id in allowed if line_id not in known_lines]
        if unknown:
            raise BusinessError(400, "dangling_clip_line", clip_id=clip_id, line_ids=unknown)
        clips.append(ClipReference(
            clip_id, text(item["source"], "source"), boolean(item["available"], "available"), allowed
        ))
        seen.add(clip_id)
    return tuple(clips)


def insert_clip_references(db: sqlite3.Connection, revision: int, clips: tuple[ClipReference, ...]) -> None:
    db.executemany('''
        INSERT INTO clips (revision, clip_id, source, available, allowed_lines)
        VALUES (?, ?, ?, ?, ?)
    ''', (
        (revision, clip.clip_id, clip.source, clip.available, json.dumps(clip.line_ids))
        for clip in clips
    ))


def require_clip_reference(db: sqlite3.Connection, revision: int, clip_id: str) -> ClipReference:
    row = db.execute('''
        SELECT clip_id, source, available, allowed_lines
        FROM clips WHERE revision = ? AND clip_id = ?
    ''', (revision, clip_id)).fetchone()
    if row is None:
        raise BusinessError(404, "clip_not_found", revision=revision, clip_id=clip_id)
    return ClipReference(row["clip_id"], row["source"], bool(row["available"]), tuple(json.loads(row["allowed_lines"])))
