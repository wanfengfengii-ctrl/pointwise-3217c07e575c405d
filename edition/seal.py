import sqlite3

from contracts import BusinessError, identifier, object_fields, positive_integer
from edition.assemble import assemble_edition_manifest
from edition.checklist import check_edition_requirements
from edition.manifest import find_sealed_manifest, insert_sealed_manifest


def seal_edition(db: sqlite3.Connection, payload: dict) -> dict:
    request = object_fields(payload, "seal", "revision", "delivery_no")
    revision = positive_integer(request["revision"], "revision")
    delivery_no = identifier(request["delivery_no"], "delivery_no")
    previous = find_sealed_manifest(db, delivery_no)
    if previous is not None:
        if previous.revision != revision:
            raise BusinessError(409, "delivery_conflict", delivery_no=delivery_no)
        return previous.payload()

    checklist = check_edition_requirements(db, revision)
    manifest = assemble_edition_manifest(checklist, delivery_no)
    insert_sealed_manifest(db, manifest)
    return manifest.payload()
