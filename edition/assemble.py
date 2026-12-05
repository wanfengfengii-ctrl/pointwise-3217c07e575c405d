from dataclasses import asdict, dataclass, field

from contracts import BusinessError
from edition.checklist import EditionChecklist
from issue.receipts import FirstReceipt


@dataclass(frozen=True)
class DeliveryEntry:
    position: int
    line_id: str
    text: str
    receipt: FirstReceipt
    correction: dict | None = field(default=None, compare=False, repr=False)

    def payload(self) -> dict:
        result = {
            "position": self.position,
            "line_id": self.line_id,
            "text": self.text,
            "receipt": asdict(self.receipt),
        }
        if self.correction is not None:
            result["correction"] = self.correction
        return result


@dataclass(frozen=True)
class EditionManifest:
    revision: int
    delivery_no: str
    entries: tuple[DeliveryEntry, ...]

    def payload(self) -> dict:
        return {
            "revision": self.revision,
            "delivery_no": self.delivery_no,
            "entries": [entry.payload() for entry in self.entries],
        }


def assemble_edition_manifest(checklist: EditionChecklist, delivery_no: str) -> EditionManifest:
    if checklist.missing:
        raise BusinessError(409, "edition_incomplete", revision=checklist.revision, missing=list(checklist.missing))
    receipts_by_line = {receipt.line_id: receipt for receipt in checklist.receipts}
    corrections = {}
    if checklist.correction is not None:
        for item in checklist.correction["lines"]:
            if item["effective_basis"] is not None:
                corrections[item["line_id"]] = {
                    "report_no": checklist.correction["report_no"],
                    "repair_receipt_no": checklist.correction["repair_receipt_no"],
                    "effective_basis": item["effective_basis"],
                }
    entries = tuple(
        DeliveryEntry(line.position, line.line_id, line.text, receipts_by_line[line.line_id],
                      corrections.get(line.line_id))
        for line in checklist.lines
        if line.line_id in receipts_by_line
    )
    return EditionManifest(checklist.revision, delivery_no, entries)
