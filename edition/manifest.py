import json
import sqlite3

from edition.assemble import DeliveryEntry, EditionManifest
from issue.receipts import FirstReceipt


def initialize_manifests(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS sealed_manifests (
            delivery_no TEXT NOT NULL PRIMARY KEY,
            revision INTEGER NOT NULL REFERENCES revisions(revision),
            entries_json TEXT NOT NULL
        )
    ''')


def insert_sealed_manifest(db: sqlite3.Connection, manifest: EditionManifest) -> None:
    entries = manifest.payload()["entries"]
    db.execute('''
        INSERT INTO sealed_manifests (delivery_no, revision, entries_json) VALUES (?, ?, ?)
    ''', (manifest.delivery_no, manifest.revision, json.dumps(entries, ensure_ascii=False)))


def find_sealed_manifest(db: sqlite3.Connection, delivery_no: str) -> EditionManifest | None:
    row = db.execute('''
        SELECT revision, delivery_no, entries_json FROM sealed_manifests WHERE delivery_no = ?
    ''', (delivery_no,)).fetchone()
    if row is None:
        return None
    entries = tuple(
        DeliveryEntry(item["position"], item["line_id"], item["text"],
                      FirstReceipt(**item["receipt"]), item.get("correction"))
        for item in json.loads(row["entries_json"])
    )
    return EditionManifest(row["revision"], row["delivery_no"], entries)
