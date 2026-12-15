"""Released text documents and stable URLs for a local document-service stand-in."""

from dataclasses import asdict, dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import quote, unquote, urlsplit

from platform_app.storage import DataError, load_json, require_text, save_json


@dataclass(frozen=True)
class ReleasedDocument:
    sku: str
    document_type: str
    language: str
    version: int
    path: str
    released: bool = True


@dataclass(frozen=True)
class ResolvedDocument:
    url: str
    requested_language: str
    fallback: bool
    document: ReleasedDocument
    file: str


class DocumentNotFound(DataError):
    """No requested/English release or no file for the selected release."""


class InvalidDocumentURL(DataError):
    """A URL is not a canonical local document reference."""


def _identity(sku: object, document_type: object, language: object) -> tuple[str, str, str]:
    sku = require_text(sku, "sku")
    document_type = require_text(document_type, "document type")
    for field, value in (("sku", sku), ("document type", document_type)):
        if value in {".", ".."} or not value.isprintable():
            raise DataError(f"{field} cannot be a dot segment or contain control characters")
    language = require_text(language, "language").lower()
    if not re.fullmatch(r"[a-z]{2,3}(?:-[a-z0-9]{2,8})*", language, flags=re.ASCII):
        raise DataError("language must be a two/three-letter code with optional hyphenated subtags")
    return sku, document_type, language


def _version(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise DataError("version must be a positive integer")
    return value


def _origin(port: int) -> str:
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise DataError("port must be an integer between 1 and 65535")
    return f"http://127.0.0.1:{port}"


def stable_url(sku: str, document_type: str, language: str, port: int = 8000) -> str:
    identity = _identity(sku, document_type, language)
    return _origin(port) + "/documents/" + "/".join(quote(part, safe="") for part in identity)


def parse_document_url(url: str) -> tuple[str, str, str]:
    try:
        parts = urlsplit(require_text(url, "document URL"))
        port = parts.port
        if (parts.scheme != "http" or port is None
                or parts.netloc != f"127.0.0.1:{port}" or parts.query or parts.fragment):
            raise ValueError("Expected a loopback HTTP URL without query or fragment")
        segments = parts.path.split("/")
        if len(segments) != 5 or segments[:2] != ["", "documents"]:
            raise ValueError("Expected /documents/<sku>/<type>/<language>")
        identity = _identity(*(unquote(part, errors="strict") for part in segments[2:]))
        if stable_url(*identity, port=port) != url:
            raise ValueError("URL must use its canonical encoded form")
        return identity
    except (ValueError, UnicodeError) as error:
        raise InvalidDocumentURL(f"Invalid local document URL: {error}") from error


def _inside_storage(storage: Path, path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(storage.resolve()):
        raise DataError("Document path must remain inside the local document storage directory")
    return resolved


def _registry(data_dir: Path) -> list[ReleasedDocument]:
    registry = data_dir / "documents.json"
    if not registry.exists():
        return []
    value = load_json(registry)
    if not isinstance(value, list):
        raise DataError("Document registry must contain a JSON list")
    documents = []
    seen = set()
    storage = data_dir / "documents"
    for index, item in enumerate(value, start=1):
        if not isinstance(item, dict) or item.get("released") is not True:
            raise DataError(f"Invalid released document entry {index}")
        sku, document_type, language = _identity(
            item.get("sku"), item.get("document_type"), item.get("language"),
        )
        version = _version(item.get("version"))
        path = require_text(item.get("path"), "Stored document path")
        relative = Path(path)
        if relative.anchor:
            raise DataError("Stored document paths must be relative to document storage")
        _inside_storage(storage, storage / relative)
        key = (sku, document_type, language, version)
        if key in seen:
            raise DataError("Duplicate document version in registry")
        seen.add(key)
        documents.append(ReleasedDocument(sku, document_type, language, version, path))
    return documents


def register_document(
    data_dir: Path, sku: str, document_type: str, language: str, version: int,
    file: Path, port: int = 8000,
) -> tuple[ReleasedDocument, str]:
    sku, document_type, language = _identity(sku, document_type, language)
    version = _version(version)
    url = stable_url(sku, document_type, language, port)
    storage = (data_dir / "documents").resolve()
    selected = _inside_storage(storage, file)
    if not selected.is_file():
        raise DataError(f"Document file not found or not a regular file: {selected}")
    selected.read_text(encoding="utf-8-sig")
    documents = _registry(data_dir)
    if any((item.sku, item.document_type, item.language, item.version)
           == (sku, document_type, language, version) for item in documents):
        raise DataError("Duplicate document version for this SKU, type and language")
    document = ReleasedDocument(
        sku, document_type, language, version, str(selected.relative_to(storage)),
    )
    save_json(data_dir / "documents.json", [asdict(item) for item in [*documents, document]])
    return document, url


def resolve_document(data_dir: Path, url: str) -> ResolvedDocument:
    sku, document_type, language = parse_document_url(url)
    matching = [
        item for item in _registry(data_dir)
        if item.sku == sku and item.document_type == document_type
    ]
    candidates = [item for item in matching if item.language == language]
    if not candidates:
        candidates = [item for item in matching if item.language == "en"]
    if not candidates:
        raise DocumentNotFound(
            f"No released document for SKU {sku!r}, type {document_type!r}, language {language!r} or en"
        )
    document = max(candidates, key=lambda item: item.version)
    selected = _inside_storage(data_dir / "documents", data_dir / "documents" / document.path)
    if not selected.is_file():
        raise DocumentNotFound(f"Registered document file not found: {selected}")
    return ResolvedDocument(url, language, document.language != language, document, str(selected))


def create_document_server(data_dir: Path, port: int = 8000) -> ThreadingHTTPServer:
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise DataError("Server port must be an integer between 0 and 65535")

    class Handler(BaseHTTPRequestHandler):
        def error_response(self, status: int, error: Exception) -> None:
            content = json.dumps({"error": str(error)}).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self) -> None:
            try:
                url = _origin(server.server_port) + self.path
                resolved = resolve_document(data_dir, url)
                content = Path(resolved.file).read_bytes()
                content.decode("utf-8-sig")
            except DocumentNotFound as error:
                self.error_response(404, error)
                return
            except InvalidDocumentURL as error:
                self.error_response(400, error)
                return
            except (DataError, OSError, UnicodeError) as error:
                self.error_response(500, error)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Language", resolved.document.language)
            self.send_header("X-Document-Version", str(resolved.document.version))
            self.send_header("X-Requested-Language", resolved.requested_language)
            self.send_header("X-Language-Fallback", str(resolved.fallback).lower())
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(content)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    return server
