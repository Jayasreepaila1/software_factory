from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from platform_app.products import import_products
from platform_app.quotes import list_requests, submit_request
from platform_app.storage import DataError


ROOT = Path(__file__).resolve().parents[1]


class QuoteTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.data = self.root / "data"
        self.catalog = self.data / "products.json"
        self.crm = self.data / "quotes.json"
        source = self.root / "products.csv"
        source.write_text(
            "sku,name,voltage_v,power_w,lifecycle\nSYN-PS24,Synthetic supply,24,120,active\n",
            encoding="utf-8",
        )
        import_products(source, self.catalog)
        self.payload = {
            "company": "Synthetic Controls", "email": "buyer@example.test",
            "country": "DE", "sku": "SYN-PS24", "quantity": 2, "consent": True,
        }

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "platform_app", "--data-dir", str(self.data), *args],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=15,
        )

    def submit_cli(self, quantity="2", email="buyer@example.test", country="DE",
                   consent=True, key=None):
        args = [
            "quotes", "submit", "--company", "Synthetic Controls", "--email", email,
            "--country", country, "--sku", "SYN-PS24", "--quantity", quantity,
        ]
        if consent:
            args.append("--consent")
        if key is not None:
            args.extend(["--idempotency-key", key])
        return self.cli(*args)

    def test_submit_inspect_and_list_persist_across_cli_processes(self):
        submitted = self.submit_cli()
        self.assertEqual(submitted.returncode, 0, submitted.stderr)
        output = json.loads(submitted.stdout)
        self.assertTrue(output["created"])
        self.assertEqual(output["integration"], "local-fake-crm")
        request = output["request"]
        self.assertTrue(request["id"].startswith("QR-"))
        self.assertEqual(request["team"], "DACH")
        self.assertEqual(request["payload"], self.payload)
        inspected = self.cli("quotes", "inspect", request["id"])
        self.assertEqual(inspected.returncode, 0, inspected.stderr)
        self.assertEqual(json.loads(inspected.stdout)["request"], request)
        listed = self.cli("quotes", "list")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(json.loads(listed.stdout)["requests"], [request])
        self.assertEqual([asdict(item) for item in list_requests(self.crm)], [request])

    def test_routes_dach_north_america_and_global_with_country_normalization(self):
        routes = {
            " de ": "DACH", "AT": "DACH", "ch": "DACH",
            "US": "North America", "ca": "North America",
            "FR": "Global", "JP": "Global", "GB": "Global", "BR": "Global", "ZA": "Global",
        }
        ids = set()
        for country, team in routes.items():
            with self.subTest(country=country):
                request, created = submit_request(
                    self.catalog, self.crm, {**self.payload, "country": country},
                )
                self.assertTrue(created)
                self.assertEqual(request.team, team)
                self.assertEqual(request.payload.country, country.strip().upper())
                ids.add(request.id)
        self.assertEqual(len(ids), len(routes))
        self.assertEqual(len(list_requests(self.crm)), len(routes))

    def test_invalid_intake_does_not_change_crm_or_catalog(self):
        submit_request(self.catalog, self.crm, self.payload)
        original_crm = self.crm.read_bytes()
        original_catalog = self.catalog.read_bytes()
        invalid = {
            "company": ["", "  ", None],
            "email": ["", "buyer@example.invalid", "buyer@@example.test",
                      ".buyer@example.test", "buyer@bad..test", "buyer@example.test.invalid"],
            "country": ["", "USA", "D1", "ZZ", "UK", None],
            "sku": ["", "UNKNOWN", "syn-ps24"],
            "quantity": [0, -1, 1.5, True, "2", None],
            "consent": [False, None, "true", 1],
        }
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    with self.assertRaises(DataError):
                        submit_request(self.catalog, self.crm, {**self.payload, field: value})
                    self.assertEqual(self.crm.read_bytes(), original_crm)
                    self.assertEqual(self.catalog.read_bytes(), original_catalog)
        missing_consent = {key: value for key, value in self.payload.items() if key != "consent"}
        with self.assertRaisesRegex(DataError, "consent"):
            submit_request(self.catalog, self.crm, missing_consent)

    def test_cli_rejects_missing_consent_non_test_contact_and_invalid_quantity(self):
        for options in ({"consent": False}, {"email": "buyer@example.invalid"},
                        {"quantity": "0"}, {"quantity": "1.5"}):
            with self.subTest(options=options):
                result = self.submit_cli(**options)
                self.assertEqual(result.returncode, 2)
                self.assertNotEqual(result.stderr, "")
                self.assertEqual(result.stdout, "")
                self.assertFalse(self.crm.exists())

    def test_idempotent_retries_across_processes_compare_normalized_payload(self):
        first = self.submit_cli(key=" retry-001 ")
        self.assertEqual(first.returncode, 0, first.stderr)
        original = self.crm.read_bytes()
        retry = self.submit_cli(key="retry-001", country="de", email="BUYER@EXAMPLE.TEST")
        self.assertEqual(retry.returncode, 0, retry.stderr)
        output = json.loads(retry.stdout)
        self.assertFalse(output["created"])
        self.assertEqual(output["request"]["id"], json.loads(first.stdout)["request"]["id"])
        self.assertEqual(len(list_requests(self.crm)), 1)
        self.assertEqual(self.crm.read_bytes(), original)

    def test_reusing_key_for_different_payload_reports_conflict(self):
        accepted = self.submit_cli(key="conflict-001")
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        original = self.crm.read_bytes()
        conflict = self.submit_cli(key="conflict-001", quantity="3")
        self.assertEqual(conflict.returncode, 3)
        self.assertEqual(json.loads(conflict.stderr)["code"], "idempotency_conflict")
        self.assertEqual(conflict.stdout, "")
        self.assertEqual(self.crm.read_bytes(), original)

    def test_identical_retry_survives_catalog_removal_and_performs_no_write(self):
        first, _ = submit_request(self.catalog, self.crm, self.payload, "persisted")
        self.catalog.unlink()
        with patch("platform_app.quotes.save_json") as save:
            retry, created = submit_request(self.catalog, self.crm, self.payload, "persisted")
        self.assertEqual(retry, first)
        self.assertFalse(created)
        save.assert_not_called()
        with self.assertRaisesRegex(DataError, "Unknown product"):
            submit_request(self.catalog, self.crm, self.payload, "new-key")

    def test_no_key_creates_independent_requests_and_empty_keys_are_rejected(self):
        first, _ = submit_request(self.catalog, self.crm, self.payload)
        second, _ = submit_request(self.catalog, self.crm, self.payload)
        self.assertNotEqual(first.id, second.id)
        self.assertEqual(len(list_requests(self.crm)), 2)
        original = self.crm.read_bytes()
        for key in ("", "  "):
            with self.subTest(key=key):
                with self.assertRaisesRegex(DataError, "idempotency key"):
                    submit_request(self.catalog, self.crm, self.payload, key)
                self.assertEqual(self.crm.read_bytes(), original)

    def test_corrupt_crm_and_unknown_ids_are_visible_errors(self):
        unknown = self.cli("quotes", "inspect", "QR-not-present")
        self.assertEqual(unknown.returncode, 2)
        self.assertIn("Unknown quote request", json.loads(unknown.stderr)["error"])
        request, _ = submit_request(self.catalog, self.crm, self.payload)
        record = asdict(request)
        for text in ("{broken", "{}", "[null]", "[{}]", json.dumps([record, record]),
                     json.dumps([{**record, "team": "Wrong team"}])):
            with self.subTest(text=text):
                self.crm.write_text(text, encoding="utf-8")
                listed = self.cli("quotes", "list")
                self.assertEqual(listed.returncode, 2)
                self.assertIn("error", json.loads(listed.stderr))
                self.assertEqual(listed.stdout, "")
                self.assertEqual(self.crm.read_text(encoding="utf-8"), text)

    def test_failed_crm_replacement_does_not_consume_idempotency_key(self):
        submit_request(self.catalog, self.crm, self.payload, "first")
        original = self.crm.read_bytes()
        with patch("platform_app.storage.os.replace", side_effect=OSError("CRM write denied")):
            with self.assertRaisesRegex(OSError, "CRM write denied"):
                submit_request(self.catalog, self.crm, self.payload, "retry-after-failure")
        self.assertEqual(self.crm.read_bytes(), original)
        self.assertEqual(list(self.data.glob(".quotes.json.*.tmp")), [])
        _, created = submit_request(self.catalog, self.crm, self.payload, "retry-after-failure")
        self.assertTrue(created)
        self.assertEqual(len(list_requests(self.crm)), 2)


if __name__ == "__main__":
    unittest.main()
