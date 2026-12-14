"""A single-case, loopback-only server for interactive local review."""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar, cast
from urllib.parse import urlsplit

from pydantic import ValidationError

from docchrono.case import Case
from docchrono.errors import DocChronoError, PersistenceError
from docchrono.exports import export_csv, export_html
from docchrono.persistence import dumps_case_data, save_case_data
from docchrono.workbench.session import Command, Revision, state

_ASSETS = {
    "index.html": "text/html",
    "style.css": "text/css",
    "app.js": "text/javascript",
    "editor.js": "text/javascript",
    "reader.js": "text/javascript",
}
_MAX_POST = 256 * 1024


def _digest(file: Path) -> bytes:
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


class Workbench(ThreadingHTTPServer):
    allow_reuse_address = False

    def __init__(
        self,
        source: Path,
        *,
        output: Path | None = None,
        previous: Path | None = None,
        port: int = 0,
    ):
        self.source = source
        self.output = output or source.with_name(source.stem + "-reviewed.json")
        if self.output.exists() or self.output.is_symlink():
            raise PersistenceError("choose a new output file to preserve existing cases")
        self.case = Case.load(source)
        self.original = Case.load(previous) if previous else self.case
        self.source_hash = _digest(source)
        self.output_hash: bytes | None = None
        self.dirty = False
        self.lock = threading.Lock()
        self.token = secrets.token_urlsafe(32)
        self.revision = self.case.revision_id
        super().__init__(("127.0.0.1", port), _Request)
        self.origin = f"http://127.0.0.1:{self.server_port}"

    @property
    def url(self) -> str:
        return f"{self.origin}/#{self.token}"

    def snapshot(self) -> dict[str, object]:
        return {
            **state(self.case),
            "revision": self.revision,
            "dirty": self.dirty,
            "name": self.source.name,
            "output": self.output.name,
            "saved": self.output_hash is not None,
        }

    def save(self) -> bool:
        if (
            self.source.is_symlink()
            or self.output.is_symlink()
            or self.source_hash != _digest(self.source)
        ):
            return False
        if self.output_hash is None:
            if self.output.exists():
                return False
        elif not self.output.exists() or self.output_hash != _digest(self.output):
            return False
        save_case_data(self.case.data, self.output, exclusive=self.output_hash is None)
        self.output_hash = _digest(self.output)
        self.dirty = False
        return True


class _Request(BaseHTTPRequestHandler):
    server_version = "DocChrono"
    sys_version = ""
    timeout: ClassVar[float | None] = 15

    @property
    def app(self) -> Workbench:
        return cast(Workbench, self.server)

    def log_message(self, format: str, *args: object) -> None:
        pass

    def _respond(
        self,
        body: bytes,
        mime: str = "application/json",
        code: int = 200,
        filename: str | None = None,
    ) -> None:
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: object, code: int = 200) -> None:
        self._respond(json.dumps(data, ensure_ascii=True).encode(), code=code)

    def _allowed(self, *, asset: bool = False) -> bool:
        host = self.headers.get_all("Host", [])
        origin = self.headers.get_all("Origin", [])
        if (
            host == [f"127.0.0.1:{self.app.server_port}"]
            and (origin == [self.app.origin] or (not origin and self.command == "GET"))
            and (
                asset
                or secrets.compare_digest(
                    self.headers.get("X-DocChrono-Token", "").encode(), self.app.token.encode()
                )
            )
        ):
            return True
        self._json({"error": "Open the private URL from your local command."}, 403)
        return False

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        name = "index.html" if url.path == "/" else url.path.removeprefix("/")
        if not self._allowed(asset=name in _ASSETS):
            return
        if name in _ASSETS:
            self._respond(Path(__file__).with_name(name).read_bytes(), _ASSETS[name])
            return
        with self.app.lock:
            case = self.app.case
            if name == "api/case":
                self._json(self.app.snapshot())
                return
            if name == "api/changes":
                diff = self.app.original.diff(case)
                changes = diff.model_dump(mode="json", exclude={"links"})
                changes["links"] = [
                    link.model_dump(mode="json")
                    for link in diff.links
                    if link.relation != "unchanged"
                ]
                self._json(changes)
                return
            if name.startswith("api/documents/"):
                identifier = name.removeprefix("api/documents/")
                for document in case.documents:
                    if document.id == identifier:
                        self._json({"text": document.raw_text})
                        return
            quotes = url.query == "quotes=1"
            if name == "api/export.csv":
                self._respond(
                    export_csv(case, include_quotes=quotes).encode(),
                    "text/csv",
                    filename="chronology.csv",
                )
                return
            if name == "api/export.html":
                self._respond(
                    export_html(case, include_quotes=quotes).encode(),
                    "text/html",
                    filename="chronology.html",
                )
                return
            if name == "api/case.json":
                self._respond(dumps_case_data(case.data), filename="reviewed-case.json")
                return
        self._json({"error": "Unknown resource."}, 404)

    def do_POST(self) -> None:
        if not self._allowed():
            return
        if self.path not in ("/api/decisions", "/api/save"):
            self._json({"error": "Unknown action."}, 404)
            return
        if self.headers.get_content_type() != "application/json":
            self._json({"error": "Expected JSON."}, 415)
            return
        size = self.headers.get("Content-Length", "")
        if (
            len(size) > 8
            or not size.isascii()
            or not size.isdigit()
            or not 0 < int(size) <= _MAX_POST
            or "Transfer-Encoding" in self.headers
            or len(self.headers.get_all("Content-Length", [])) != 1
        ):
            self._json({"error": "Submit a smaller edit."}, 413)
            return
        try:
            content = self.rfile.read(int(size))
            model = Command if self.path == "/api/decisions" else Revision
            command = model.model_validate_json(content)
            with self.app.lock:
                if command.revision != self.app.revision:
                    self._json(
                        {"error": "Another tab changed this case. Reload to see its edits."}, 409
                    )
                    return
                if isinstance(command, Command):
                    updated = command.apply(self.app.case)
                    self.app.revision = updated.revision_id
                    self.app.case = updated
                    self.app.dirty = True
                elif not self.app.save():
                    self._json(
                        {"error": "A file changed on disk. Download a copy before reopening."}, 409
                    )
                    return
                self._json(self.app.snapshot())
        except ValidationError:
            self._json({"error": "Check the supplied fields, dates and evidence selection."}, 400)
        except (OSError, PersistenceError):
            self._json({"error": "Could not save. Download a copy to keep your edits."}, 422)
        except DocChronoError as error:
            self._json({"error": str(error)}, 422)
