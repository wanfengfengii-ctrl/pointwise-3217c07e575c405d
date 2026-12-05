from dataclasses import dataclass
import sqlite3

from contracts import BusinessError, identifier, object_fields, positive_integer
from draft.clips import require_clip_reference
from draft.revisions import require_frozen_revision


@dataclass(frozen=True)
class PlaybackSource:
    revision: int
    clip_id: str
    source: str
    allowed_lines: tuple[str, ...]


def verify_playback_source(db: sqlite3.Connection, revision: int, raw_clip) -> PlaybackSource:
    require_frozen_revision(db, revision)
    clip_key = object_fields(raw_clip, "clip", "revision", "clip_id")
    origin = positive_integer(clip_key["revision"], "clip.revision")
    clip_id = identifier(clip_key["clip_id"], "clip.clip_id")
    if origin != revision:
        raise BusinessError(400, "clip_wrong_revision", revision=revision, clip_revision=origin)
    reference = require_clip_reference(db, origin, clip_id)
    if not reference.available:
        raise BusinessError(400, "clip_unavailable", revision=revision, clip_id=clip_id)
    return PlaybackSource(origin, clip_id, reference.source, reference.line_ids)
