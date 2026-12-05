import sqlite3

from contracts import BusinessError, identifier, object_fields
from edition.manifest import find_sealed_manifest


def get_delivery(db: sqlite3.Connection, payload: dict) -> dict:
    request = object_fields(payload, "delivery", "delivery_no")
    delivery_no = identifier(request["delivery_no"], "delivery_no")
    manifest = find_sealed_manifest(db, delivery_no)
    if manifest is None:
        raise BusinessError(404, "delivery_not_found", delivery_no=delivery_no)
    return manifest.payload()
