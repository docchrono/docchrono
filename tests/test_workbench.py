from __future__ import annotations

import json
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

import pytest

from docchrono import Case, PersistenceError
from docchrono.persistence import loads_case_data
from docchrono.workbench import Workbench


@pytest.fixture
def source(tmp_path: Path) -> Path:
    doc = tmp_path / "approval.txt"
    doc.write_text(
        "Jordan Ellis approved Contract #428 on March 3, 2026.\n"
        "🔎 Funds cleared. <img src='https://invalid.test/x'>",
        encoding="utf-8",
    )
    return Case.build(doc).save(tmp_path / "opening.json")


@contextmanager
def running(source: Path, output: Path | None = None) -> Generator[Workbench, None, None]:
    with Workbench(source, output=output) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join(timeout=5)


def request(
    server: Workbench,
    path: str,
    action: Mapping[str, object] | None = None,
    expected: int = 200,
    headers: Mapping[str, str] | None = None,
) -> bytes:
    conn = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
    try:
        auth = {
            "X-DocChrono-Token": server.token,
            "Origin": server.origin,
            "Content-Type": "application/json",
        }
        conn.request(
            "POST" if action is not None else "GET",
            path,
            json.dumps(action) if action is not None else None,
            {**auth, **(headers or {})},
        )
        response = conn.getresponse()
        content = response.read()
        assert response.status == expected, content[:400]
        assert response.getheader("Cache-Control") == "no-store"
        assert "frame-ancestors 'none'" in str(response.getheader("Content-Security-Policy"))
        assert response.getheader("Access-Control-Allow-Origin") is None
        return content
    finally:
        conn.close()


def test_serves_only_static_assets_or_authorized_case(source: Path) -> None:
    with running(source) as server:
        assert server.server_address[0] == "127.0.0.1"
        for page in ("/", "/app.js", "/reader.js", "/editor.js", "/style.css"):
            data = request(server, page)
            assert data and b"Jordan Ellis" not in data and server.token.encode() not in data
        request(server, "/api/case", expected=403, headers={"X-DocChrono-Token": ""})
        request(server, "/api/case", expected=403, headers={"Host": "invalid.test"})
        request(server, "/api/save", {}, 403, {"Origin": "https://invalid.test"})
        request(server, "/api/save", {}, 415, {"Content-Type": "text/plain"})
        request(server, "/opening.json", expected=404)
        request(server, "/api/documents/unknown", expected=404)
        state = request(server, "/api/case")
        assert b"Funds cleared" not in state and b"opening.json" in state
        assert source.parent.name.encode() not in state
        document = json.loads(state)["documents"][0]
        response = request(server, "/api/documents/" + document["id"])
        assert "Funds cleared" in json.loads(response)["text"]
        request(
            server,
            "/api/decisions",
            {"revision": "unknown", "action": "reject", "target": "bad"},
            409,
        )
        request(server, "/api/save", {"revision": "test", "output": "ignored"}, 400)
        request(server, "/api/decisions", {"action": "unknown"}, 400)


def test_review_save_recovery_and_stale_tab(source: Path, tmp_path: Path) -> None:
    output = tmp_path / "checked.json"
    original = source.read_bytes()
    with running(source, output) as server:
        state = json.loads(request(server, "/api/case"))
        claim = state["claims"][0]
        rev = state["revision"]
        payload = {
            "action": "accept",
            "target": claim["id"],
            "revision": rev,
            "actor": "A reviewer",
        }
        updated = json.loads(request(server, "/api/decisions", payload))
        assert updated["dirty"] and updated["revision"] != rev
        request(server, "/api/decisions", payload, 409)
        latest = updated["revision"]
        request(server, "/api/save", {"revision": latest})
        assert output.exists() and source.read_bytes() == original
        reloaded = Case.load(output)
        reviewed = reloaded.review_decisions[0]
        assert reviewed.actor == "A reviewer" and reviewed.recorded_at
        assert reloaded.review.status(claim["id"]).state == "reviewed"
        doc = reloaded.documents[0]
        start = doc.raw_text.index("Funds")
        draft = {
            "document_id": doc.id,
            "raw_start": start,
            "raw_end": start + len("Funds cleared."),
            "predicate": "SETTLED",
            "participants": [{"role": "object", "literal": "Contract #428"}],
        }
        manual = {"action": "add", "revision": latest, "drafts": [draft]}
        added = json.loads(request(server, "/api/decisions", manual))
        assert len(added["claims"]) == 2
        assert b"SETTLED" in request(server, "/api/export.csv")
        assert b"Funds cleared" not in request(server, "/api/export.html")
        assert b"Funds cleared" in request(server, "/api/export.html?quotes=1")
        assert json.loads(request(server, "/api/changes"))["added_claims"]
        output.write_bytes(b"external changes")
        request(server, "/api/save", {"revision": added["revision"]}, 409)
        assert output.read_bytes() == b"external changes"
        recovered = Case(loads_case_data(request(server, "/api/case.json")))
        assert len(recovered.claims) == 2 and recovered.revision_id == added["revision"]
        assert source.read_bytes() == original


def test_save_protects_existing_target_and_changed_input(source: Path, tmp_path: Path) -> None:
    with pytest.raises(PersistenceError):
        Workbench(source, output=source)
    with running(source) as server:
        state = json.loads(request(server, "/api/case"))
        source.write_bytes(b"changed on disk")
        request(server, "/api/save", {"revision": state["revision"]}, 409)
        assert source.read_bytes() == b"changed on disk"
    assert not (tmp_path / "opening-reviewed.json").exists()


def test_save_error_keeps_edits_and_offers_download(source: Path, tmp_path: Path) -> None:
    with running(source, tmp_path / "not-created" / "edited.json") as server:
        state = json.loads(request(server, "/api/case"))
        target = state["claims"][0]["id"]
        update = json.loads(
            request(
                server,
                "/api/decisions",
                {
                    "revision": state["revision"],
                    "action": "note",
                    "target": target,
                    "text": "Check minutes",
                },
            )
        )
        request(server, "/api/save", {"revision": update["revision"]}, 422)
        assert b"Check minutes" in request(server, "/api/case.json")
        assert json.loads(request(server, "/api/case"))["dirty"] is True
