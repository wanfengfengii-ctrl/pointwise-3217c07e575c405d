from contextlib import contextmanager
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from edition.service import WorkroomHTTPServer, WorkroomRequestHandler


class DemoHandler(WorkroomRequestHandler):
    def log_message(self, format, *args):
        pass


@contextmanager
def live_service(database):
    with WorkroomHTTPServer(database, 0, DemoHandler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def post(base, operation, *, status=200, **payload):
    request = Request(
        f"{base}/{operation}", data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        response = build_opener(ProxyHandler({})).open(request, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        result = json.load(response)
        check(response.code, status)
        return result


def check(actual, expected):
    if actual != expected:
        raise AssertionError(f"Expected {expected!r}, received {actual!r}")


def main():
    with TemporaryDirectory() as directory:
        database = Path(directory) / "workroom.sqlite3"
        with live_service(database) as base:
            draft = post(
                base, "freeze", title="河堤入口口述版",
                lines=[{"line_id": "z-entry", "position": 1, "text": "请从东边入口进入。", "required": True},
                       {"line_id": "a-turn", "position": 2, "text": "沿扶手向左转。", "required": True}],
                clips=[{"clip_id": "walk", "source": "青溪试录/全段", "available": True,
                        "line_ids": ["z-entry", "a-turn"]},
                       {"clip_id": "entry", "source": "青溪试录/入口补听", "available": True,
                        "line_ids": ["z-entry"]}],
            )
            revision = draft["revision"]
            post(base, "listen", revision=revision, clip=draft["clips"][0], occurrence="甲",
                 heard_text="请从东边入口进入。沿扶手向左转。", line_ids=["z-entry", "a-turn"])
            post(base, "listen", revision=revision, clip=draft["clips"][1], occurrence="乙",
                 heard_text="请从东边入口进入。", line_ids=["z-entry"])
            candidates = {}
            for line_id in ("z-entry", "a-turn"):
                result = post(base, "candidates", revision=revision, line_id=line_id)
                candidates[line_id] = [row["occurrence"] for row in result["candidates"]]
            check(candidates, {"z-entry": ["甲", "乙"], "a-turn": ["甲"]})
            first_approval = post(base, "admit", revision=revision, line_id="z-entry", request_no="admit-entry")
            second_approval = post(base, "admit", revision=revision, line_id="a-turn", request_no="admit-turn")
            check([first_approval["approved"], second_approval["approved"]], [True, True])
            first = post(base, "issue", revision=revision, line_id="z-entry", request_no="issue-entry")
            refusal = post(base, "seal", status=409, revision=revision, delivery_no="desk-1")
            check(refusal["error"], "edition_incomplete")
            check(refusal["missing"], ["a-turn"])
            absent = post(base, "delivery", status=404, delivery_no="desk-1")
            check(absent["error"], "delivery_not_found")
            second = post(base, "issue", revision=revision, line_id="a-turn", request_no="issue-turn")
            picks = [first["occurrence"], second["occurrence"]]
            check(picks, ["乙", "甲"])
            manifest = post(base, "seal", revision=revision, delivery_no="desk-1")
        with live_service(database) as base:
            check(post(base, "receipt", request_no="issue-entry"), first)
            check(post(base, "receipt", request_no="issue-turn"), second)
            readback = post(base, "delivery", delivery_no="desk-1")
            check(readback, manifest)

        downstream = [[item["line_id"], item["receipt"]["occurrence"], item["receipt"]["source"]]
                      for item in readback["entries"]]
        expected_downstream = [["z-entry", "乙", "青溪试录/入口补听"], ["a-turn", "甲", "青溪试录/全段"]]
        check(downstream, expected_downstream)
        check([item["receipt"] for item in readback["entries"]], [first, second])
        print("POINTWISE_SCENARIO " + json.dumps({
            "case_id": "v5", "input": {"candidates": candidates, "issue_order": ["z-entry", "a-turn"]},
            "expected": ["乙", "甲"], "actual": picks,
            "downstream_expected": expected_downstream, "downstream_actual": downstream,
            "code_paths": ["review/candidates.py", "admission/requests.py", "admission/matching.py",
                           "issue/acceptance.py", "edition/seal.py", "edition/readback.py"],
            "oracle": "转向讲词只有甲，入口讲词须用乙；封存按稿序，原片出处取自各次实听的固定来源。",
        }, ensure_ascii=False))


if __name__ == "__main__":
    main()
