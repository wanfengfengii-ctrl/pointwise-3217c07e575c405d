from dataclasses import asdict, dataclass

from contracts import BusinessError
from edition.checklist import EditionChecklist
from issue.receipts import FirstReceipt


@dataclass(frozen=True)
class DeliveryEntry:
    position: int
    line_id: str
    text: str
    receipt: FirstReceipt


@dataclass(frozen=True)
class EditionManifest:
    revision: int
    delivery_no: str
    entries: tuple[DeliveryEntry, ...]

    def payload(self) -> dict:
        return {
            "revision": self.revision,
            "delivery_no": self.delivery_no,
            "entries": [asdict(entry) for entry in self.entries],
        }


def assemble_edition_manifest(checklist: EditionChecklist, delivery_no: str) -> EditionManifest:
    if checklist.missing:
        raise BusinessError(409, "edition_incomplete", revision=checklist.revision, missing=list(checklist.missing))
    receipts_by_line = {receipt.line_id: receipt for receipt in checklist.receipts}
    entries = tuple(
        DeliveryEntry(line.position, line.line_id, line.text, receipts_by_line[line.line_id])
        for line in checklist.lines
        if line.line_id in receipts_by_line
    )
    return EditionManifest(checklist.revision, delivery_no, entries)
