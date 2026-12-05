import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from edition.service import WorkroomHTTPServer, WorkroomRequestHandler
from workday import check, live_service, post


def seed_workroom(base):
    lines = [
        {"line_id": line, "position": position, "text": body, "required": position <= 2}
        for position, (line, body) in enumerate([
            ("A", "请从木门进。"), ("B", "沿石阶向左。"),
            ("C", "台边有扶手。"), ("D", "墙旁有座位。"),
        ], start=1)
    ]
    draft = post(
        base, "freeze", title="青溪试读册", lines=lines,
        clips=[
            {"clip_id": "original", "source": "试读册/原片", "available": True, "line_ids": ["A", "B"]},
            {"clip_id": "supplement", "source": "试读册/补听", "available": True,
             "line_ids": ["A", "B", "C", "D"]},
        ],
    )
    revision = draft["revision"]
    original, supplement = draft["clips"]
    receipts = {}
    for entry, occurrence in zip(lines, ("p", "q")):
        line = entry["line_id"]
        post(base, "listen", revision=revision, clip=original, occurrence=occurrence,
             heard_text=entry["text"], line_ids=[line])
        approval = post(base, "admit", revision=revision, line_id=line, request_no=f"admit-{line}")
        check(approval["approved"], True)
        receipts[line] = post(base, "issue", revision=revision, line_id=line, request_no=f"issue-{line}")
        check(receipts[line]["occurrence"], occurrence)
    old = post(base, "seal", revision=revision, delivery_no="first-book")
    check([entry["receipt"] for entry in old["entries"]], [receipts["A"], receipts["B"]])
    post(base, "listen", revision=revision, clip=supplement, occurrence="u",
         heard_text="沿石阶向左。", line_ids=["B"])
    return {"revision": revision, "clip": supplement, "old_delivery": old, "original_receipts": receipts}


def prepare(database):
    with live_service(database) as base:
        scene = seed_workroom(base)
    with live_service(database) as base:
        check(post(base, "delivery", delivery_no="first-book"), scene["old_delivery"])
        for receipt in scene["original_receipts"].values():
            check(post(base, "receipt", request_no=receipt["request_no"]), receipt)
    print(json.dumps(scene, ensure_ascii=False))


class PlatformHandler(WorkroomRequestHandler):
    def do_GET(self):
        if self.path == "/ready":
            self.write_json(200, {"ready": True})
        else:
            self.write_json(404, {"error": "unknown_operation"})


def serve(database, port):
    with WorkroomHTTPServer(database, port, PlatformHandler) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    parser = argparse.ArgumentParser(description="运行发行服务或准备重报演练的原册")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("check")
    fixture = actions.add_parser("fixture")
    fixture.add_argument("database", type=Path)
    start = actions.add_parser("start")
    start.add_argument("--host", choices=["127.0.0.1"], default="127.0.0.1")
    start.add_argument("--port", type=int, default=8765)
    start.add_argument("--database", type=Path)
    args = parser.parse_args()

    if args.action == "fixture":
        with args.database.open("xb"):
            pass
        prepare(args.database)
        return
    if args.action == "start" and args.database is not None:
        serve(args.database, args.port)
        return
    with TemporaryDirectory() as directory:
        database = Path(directory) / "workroom.sqlite3"
        if args.action == "check":
            prepare(database)
        else:
            serve(database, args.port)


if __name__ == "__main__":
    main()
