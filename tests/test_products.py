from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from platform_app.products import ImportValidationError, import_products, list_products


ROOT = Path(__file__).resolve().parents[1]
HEADER = "sku,name,voltage_v,power_w,lifecycle\n"
VALID = HEADER + "SYN-24,Synthetic supply,24,120,active\n"


class ProductTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "input.csv"
        self.data = self.root / "data"
        self.catalog = self.data / "products.json"

    def source_file(self, text):
        self.source.write_text(text, encoding="utf-8")
        return self.source

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "platform_app", "--data-dir", str(self.data), *args],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=15,
        )

    def seed(self):
        import_products(self.source_file(VALID), self.catalog)
        return self.catalog.read_bytes()

    def test_valid_csv_replaces_catalog_and_lists_via_cli(self):
        self.seed()
        self.source_file(
            "\ufeffname,lifecycle,power_w,sku,voltage_v\n"
            '"Synthetic, new supply",new,60, SYN-12 ,12\n'
            "Synthetic active supply,active,1.2e2,SYN-48,48\n"
            "Synthetic retired supply,end_of_life,240,SYN-24B,24\n"
        )
        imported = self.cli("products", "import", str(self.source))
        self.assertEqual(imported.returncode, 0, imported.stderr)
        self.assertEqual(json.loads(imported.stdout)["imported"], 3)
        listed = self.cli("products", "list")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        products = json.loads(listed.stdout)["products"]
        self.assertEqual([item["sku"] for item in products], ["SYN-12", "SYN-48", "SYN-24B"])
        self.assertEqual(products[0], {
            "sku": "SYN-12", "name": "Synthetic, new supply", "voltage_v": 12.0,
            "power_w": 60.0, "lifecycle": "new",
        })
        self.assertEqual([item["lifecycle"] for item in products],
                         ["new", "active", "end_of_life"])
        self.assertEqual(products[1]["power_w"], 120.0)
        self.assertEqual([asdict(item) for item in list_products(self.catalog)], products)

    def test_reports_all_bad_rows_and_reasons_without_replacing_catalog(self):
        original = self.seed()
        self.source_file(
            HEADER
            + ", ,0,nan,retired\n"
            + "DUP,One,24,48,active\n"
            + " DUP ,Two,inf,-1,new\n"
            + "BROKEN,Thing,nope,wat,active\n\n"
        )
        result = self.cli("products", "import", str(self.source))
        self.assertEqual(result.returncode, 2)
        errors = {item["row"]: item["reasons"] for item in json.loads(result.stderr)["rows"]}
        self.assertEqual(set(errors), {2, 3, 4, 5, 6})
        self.assertEqual(len(errors[2]), 5)
        self.assertIn("Duplicate SKU", errors[3][0])
        self.assertEqual(len(errors[4]), 3)
        self.assertEqual(len(errors[5]), 2)
        self.assertIn("Expected 5 columns", errors[6][0])
        self.assertEqual(self.catalog.read_bytes(), original)

    def test_nonfinite_nonpositive_and_nonnumeric_fields_are_rejected(self):
        for value in ("", "0", "-1", "nan", "NaN", "inf", "-inf", "1e999", "invalid"):
            with self.subTest(value=value):
                self.source_file(HEADER + f"SYN,Bad supply,{value},{value},active\n")
                with self.assertRaises(ImportValidationError) as caught:
                    import_products(self.source, self.catalog)
                self.assertEqual(caught.exception.errors[0].row, 2)
                self.assertEqual(caught.exception.errors[0].reasons, [
                    "voltage_v must be a finite positive number",
                    "power_w must be a finite positive number",
                ])
                self.assertFalse(self.catalog.exists())

    def test_invalid_headers_and_csv_structure_preserve_catalog(self):
        original = self.seed()
        cases = [
            ("", 1),
            ("sku,name,voltage_v,power_w\n", 1),
            ("sku,name,voltage_v,power_w,sku\n", 1),
            (HEADER.rstrip() + ",extra\n", 1),
            (HEADER + "SYN,Supply,24\n", 2),
            (HEADER + "SYN,Supply,24,120,active,extra\n", 2),
            (HEADER + 'SYN,"Unclosed,24,120,active\n', 2),
            (HEADER + 'SYN,"Supply"x,24,120,active\n', 2),
        ]
        for text, row in cases:
            with self.subTest(text=text):
                with self.assertRaises(ImportValidationError) as caught:
                    import_products(self.source_file(text), self.catalog)
                self.assertEqual(caught.exception.errors[0].row, row)
                self.assertEqual(self.catalog.read_bytes(), original)

    def test_multiline_csv_errors_use_physical_starting_lines(self):
        self.source_file(
            HEADER + 'ONE,"Synthetic\nsupply",24,0,new\nTWO,Other,0,120,active\n'
        )
        with self.assertRaises(ImportValidationError) as caught:
            import_products(self.source, self.catalog)
        self.assertEqual([error.row for error in caught.exception.errors], [2, 4])
        self.assertFalse(self.catalog.exists())

    def test_failed_atomic_replacement_preserves_catalog_and_cleans_temporary_file(self):
        original = self.seed()
        self.source_file(HEADER + "OTHER,Other supply,12,60,new\n")
        with patch("platform_app.storage.os.replace", side_effect=OSError("Replacement denied")):
            with self.assertRaisesRegex(OSError, "Replacement denied"):
                import_products(self.source, self.catalog)
        self.assertEqual(self.catalog.read_bytes(), original)
        self.assertEqual(list(self.data.iterdir()), [self.catalog])

    def test_header_only_import_clears_catalog_and_missing_catalog_lists_empty(self):
        listed = self.cli("products", "list")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(json.loads(listed.stdout)["products"], [])
        self.seed()
        self.assertEqual(import_products(self.source_file(HEADER), self.catalog), [])
        self.assertEqual(list_products(self.catalog), [])
        self.assertEqual(json.loads(self.catalog.read_text(encoding="utf-8")), [])

    def test_missing_source_and_corrupt_catalog_are_visible_cli_errors(self):
        missing = self.cli("products", "import", str(self.source))
        self.assertEqual(missing.returncode, 2)
        self.assertIn("error", json.loads(missing.stderr))
        self.assertFalse(self.catalog.exists())
        self.data.mkdir()
        for text in ("{broken", "{}", "[null]", '[{"sku": "SYN"}]'):
            with self.subTest(text=text):
                self.catalog.write_text(text, encoding="utf-8")
                listed = self.cli("products", "list")
                self.assertEqual(listed.returncode, 2)
                self.assertIn("error", json.loads(listed.stderr))
                self.assertEqual(listed.stdout, "")

    def test_health_remains_local_only(self):
        result = self.cli("health")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"status": "ok", "integrations": "local-only"})


if __name__ == "__main__":
    unittest.main()
