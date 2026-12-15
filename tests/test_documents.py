from dataclasses import asdict
from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from platform_app.documents import (
    DocumentNotFound, InvalidDocumentURL, create_document_server,
    register_document, resolve_document, stable_url,
)
from platform_app.storage import DataError


ROOT = Path(__file__).resolve().parents[1]


class DocumentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.data = self.root / "data"
        self.storage = self.data / "documents"
        self.storage.mkdir(parents=True)
        self.registry = self.data / "documents.json"

    def text_file(self, name, content="Synthetic equipment manual.\n"):
        file = self.storage / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8")
        return file

    def register(self, version=1, language="en", sku="SYN-PS24", document_type="manual",
                 file=None, port=8000):
        if file is None:
            file = self.text_file(f"{sku.replace('/', '-')}-{document_type}-{language}-{version}.txt")
        return register_document(self.data, sku, document_type, language, version, file, port)

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "platform_app", "--data-dir", str(self.data), "documents", *args],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=15,
        )

    def start_server(self):
        server = create_document_server(self.data, 0)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def stop():
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive(), "Loopback server did not stop")

        self.addCleanup(stop)
        return server

    def http_get(self, url):
        parsed = urlsplit(url)
        self.assertEqual(parsed.hostname, "127.0.0.1")
        connection = HTTPConnection(parsed.hostname, parsed.port, timeout=5)
        try:
            connection.request("GET", parsed.path)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_cli_register_resolve_and_reuse_exact_url_after_new_release(self):
        first_file = self.text_file("en-v1.txt", "Synthetic first release.\n")
        first = self.cli(
            "register", "--sku", "SYN-PS24", "--type", "manual",
            "--language", "en", "--version", "1", "--file", str(first_file),
        )
        self.assertEqual(first.returncode, 0, first.stderr)
        url = json.loads(first.stdout)["url"]
        resolved = self.cli("resolve", "--sku", "SYN-PS24", "--type", "manual", "--language", "en")
        self.assertEqual(resolved.returncode, 0, resolved.stderr)
        self.assertEqual(json.loads(resolved.stdout)["url"], url)
        self.assertEqual(json.loads(resolved.stdout)["document"]["version"], 1)
        next_file = self.text_file("en-v7.txt", "Synthetic seventh release.\n")
        next_release = self.cli(
            "register", "--sku", "SYN-PS24", "--type", "manual",
            "--language", "EN", "--version", "7", "--file", str(next_file),
        )
        self.assertEqual(next_release.returncode, 0, next_release.stderr)
        self.assertEqual(json.loads(next_release.stdout)["url"], url)
        registry = self.registry.read_bytes()
        latest = self.cli("resolve", url)
        self.assertEqual(latest.returncode, 0, latest.stderr)
        output = json.loads(latest.stdout)
        self.assertEqual(output["url"], url)
        self.assertEqual(output["document"]["version"], 7)
        self.assertEqual(Path(output["file"]), next_file.resolve())
        self.assertFalse(output["fallback"])
        self.assertEqual(self.registry.read_bytes(), registry)

    def test_requested_language_highest_version_is_scoped_to_sku_and_type(self):
        self.register(20, "en")
        for version in (3, 1, 2):
            self.register(version, "de")
        self.register(50, "de", sku="OTHER")
        self.register(60, "de", document_type="quickstart")
        url = stable_url("SYN-PS24", "manual", "DE")
        resolved = resolve_document(self.data, url)
        self.assertEqual(resolved.document.version, 3)
        self.assertEqual(resolved.document.language, "de")
        self.assertFalse(resolved.fallback)
        self.assertEqual(resolved.url, url)

    def test_english_fallback_is_explicit_and_never_uses_another_language(self):
        self.register(1, "en")
        self.register(4, "en")
        self.register(10, "fr")
        url = stable_url("SYN-PS24", "manual", "de")
        resolved = self.cli("resolve", url)
        self.assertEqual(resolved.returncode, 0, resolved.stderr)
        output = json.loads(resolved.stdout)
        self.assertEqual(output["url"], url)
        self.assertTrue(output["fallback"])
        self.assertEqual(output["requested_language"], "de")
        self.assertEqual(output["document"]["language"], "en")
        self.assertEqual(output["document"]["version"], 4)
        self.register(1, "fr", document_type="french-only")
        missing = self.cli("resolve", stable_url("SYN-PS24", "french-only", "de"))
        self.assertEqual(missing.returncode, 4)
        self.assertEqual(json.loads(missing.stderr)["code"], "document_not_found")
        self.assertEqual(missing.stdout, "")
        with self.assertRaises(DocumentNotFound):
            resolve_document(self.data, stable_url("MISSING", "manual", "en"))

    def test_invalid_versions_and_invalid_text_do_not_mutate_registry(self):
        self.register()
        original = self.registry.read_bytes()
        file = self.text_file("candidate.txt")
        for version in (0, -1, True, 1.5, "2", None):
            with self.subTest(version=version):
                with self.assertRaisesRegex(DataError, "positive integer"):
                    self.register(version=version, file=file)
                self.assertEqual(self.registry.read_bytes(), original)
        file.write_bytes(b"\xff\xfe")
        with self.assertRaises(UnicodeError):
            self.register(version=2, file=file)
        self.assertEqual(self.registry.read_bytes(), original)
        invalid_cli = self.cli(
            "register", "--sku", "SYN-PS24", "--type", "manual", "--language", "en",
            "--version", "1.5", "--file", str(file),
        )
        self.assertEqual(invalid_cli.returncode, 2)
        self.assertNotEqual(invalid_cli.stderr, "")

    def test_missing_non_file_and_outside_storage_paths_are_rejected(self):
        self.register()
        original = self.registry.read_bytes()
        outside = self.data / "outside.txt"
        outside.write_text("Synthetic outside-storage text.\n", encoding="utf-8")
        for file in (self.storage / "missing.txt", self.storage, outside,
                     self.storage / ".." / "outside.txt"):
            with self.subTest(file=file):
                with self.assertRaises(DataError):
                    self.register(version=2, file=file)
                self.assertEqual(self.registry.read_bytes(), original)
        self.assertEqual(outside.read_text(encoding="utf-8"), "Synthetic outside-storage text.\n")

    def test_duplicate_versions_are_scoped_to_product_type_and_language(self):
        self.register()
        original = self.registry.read_bytes()
        with self.assertRaisesRegex(DataError, "Duplicate"):
            self.register(language=" EN ", file=self.text_file("different.txt"))
        self.assertEqual(self.registry.read_bytes(), original)
        self.register(language="de")
        self.register(document_type="quickstart")
        self.register(sku="OTHER")
        self.assertEqual(len(json.loads(self.registry.read_text(encoding="utf-8"))), 4)

    def test_escaped_identifiers_and_invalid_keys_urls_and_ports(self):
        sku, document_type, language = "SYN/24 %", "service & setup", "de-CH"
        _, url = self.register(sku=sku, document_type=document_type, language=language)
        self.assertIn("SYN%2F24%20%25/service%20%26%20setup/de-ch", url)
        resolved = resolve_document(self.data, url)
        self.assertEqual(resolved.document.sku, sku)
        self.assertEqual(resolved.document.document_type, document_type)
        self.assertEqual(resolved.document.language, "de-ch")
        for args in (("", "manual", "en"), ("..", "manual", "en"),
                     ("SKU", ".", "en"), ("SKU\nx", "manual", "en"),
                     ("SKU", "manual", "en_US"), ("SKU", "manual", "../en")):
            with self.subTest(args=args):
                with self.assertRaises(DataError):
                    stable_url(*args)
        for invalid in (
            "https://documents.example.test/documents/SYN/manual/en",
            "file:///C:/synthetic.txt", url + "?version=1", url + "#fragment",
            "http://127.0.0.1:8000/not-documents/SYN/manual/en",
            "http://127.0.0.1:bad/documents/SYN/manual/en",
            "http://127.0.0.1:8000/documents/%FF/manual/en",
        ):
            with self.subTest(url=invalid):
                with self.assertRaises(InvalidDocumentURL):
                    resolve_document(self.data, invalid)
        original = self.registry.read_bytes()
        for port in (0, -1, 65536, True):
            with self.subTest(port=port):
                with self.assertRaisesRegex(DataError, "port"):
                    self.register(2, file=self.text_file("port.txt"), port=port)
                self.assertEqual(self.registry.read_bytes(), original)
        mixed = self.cli("resolve", url, "--language", "en")
        self.assertEqual(mixed.returncode, 2)
        self.assertIn("not both", json.loads(mixed.stderr)["error"])

    def test_missing_selected_release_and_corrupt_registry_fail_explicitly(self):
        self.register(1)
        latest_file = self.text_file("latest.txt")
        latest, url = self.register(2, file=latest_file)
        latest_file.unlink()
        missing = self.cli("resolve", url)
        self.assertEqual(missing.returncode, 4)
        self.assertIn("file not found", json.loads(missing.stderr)["error"])
        record = asdict(latest)
        for text in ("{broken", "{}", "[null]", "[{}]", json.dumps([record, record]),
                     json.dumps([{**record, "path": str(self.data / "outside.txt")}]),
                     json.dumps([{**record, "path": str(Path("..") / "outside.txt")}]),
                     json.dumps([{**record, "released": False}])):
            with self.subTest(text=text):
                self.registry.write_text(text, encoding="utf-8")
                result = self.cli("resolve", url)
                self.assertEqual(result.returncode, 2)
                self.assertIn("error", json.loads(result.stderr))
                self.assertEqual(result.stdout, "")
                self.assertEqual(self.registry.read_text(encoding="utf-8"), text)

    def test_failed_registry_replacement_keeps_previous_release(self):
        _, url = self.register(1)
        original = self.registry.read_bytes()
        with patch("platform_app.storage.os.replace", side_effect=OSError("Registry write denied")):
            with self.assertRaisesRegex(OSError, "Registry write denied"):
                self.register(2)
        self.assertEqual(self.registry.read_bytes(), original)
        self.assertEqual(resolve_document(self.data, url).document.version, 1)
        self.assertEqual(list(self.data.glob(".documents.json.*.tmp")), [])

    def test_http_stable_url_serves_new_releases_and_explicit_fallback(self):
        server = self.start_server()
        self.assertEqual(server.server_address[0], "127.0.0.1")
        url = stable_url("SYN-PS24", "manual", "de", server.server_port)
        first = self.text_file("first.txt", "Synthetic English v1.\n")
        self.register(1, file=first, port=server.server_port)
        status, headers, content = self.http_get(url)
        self.assertEqual(status, 200)
        self.assertEqual(content, first.read_bytes())
        self.assertEqual(headers["X-Language-Fallback"], "true")
        self.assertEqual(headers["Content-Language"], "en")
        self.assertEqual(headers["X-Requested-Language"], "de")
        self.assertEqual(headers["X-Document-Version"], "1")
        self.assertEqual(headers["Cache-Control"], "no-store")
        next_file = self.text_file("next.txt", "Synthetic English v5.\n")
        self.register(5, file=next_file, port=server.server_port)
        status, headers, content = self.http_get(url)
        self.assertEqual(status, 200)
        self.assertEqual(content, next_file.read_bytes())
        self.assertEqual(headers["X-Document-Version"], "5")
        german = self.text_file("german.txt", "Synthetic German v1.\n")
        self.register(1, "de", file=german, port=server.server_port)
        status, headers, content = self.http_get(url)
        self.assertEqual(status, 200)
        self.assertEqual(content, german.read_bytes())
        self.assertEqual(headers["X-Language-Fallback"], "false")
        self.assertEqual(headers["Content-Language"], "de")
        self.assertEqual(headers["X-Document-Version"], "1")

    def test_http_not_found_invalid_url_and_corrupt_storage_are_errors(self):
        server = self.start_server()
        url = stable_url("SYN-PS24", "manual", "de", server.server_port)
        status, headers, content = self.http_get(url)
        self.assertEqual(status, 404)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("error", json.loads(content))
        invalid = f"http://127.0.0.1:{server.server_port}/outside"
        status, _, content = self.http_get(invalid)
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(content))
        self.registry.write_text("{broken", encoding="utf-8")
        status, _, content = self.http_get(url)
        self.assertEqual(status, 500)
        self.assertIn("Invalid JSON", json.loads(content)["error"])


if __name__ == "__main__":
    unittest.main()
