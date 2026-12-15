import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from factory import Factory, FactoryError, write_json


BASE_TEST = """import unittest
class BaselineTests(unittest.TestCase):
    def test_existing_behavior(self):
        self.assertEqual(2 + 2, 4)
"""
FEATURE_TEST = """import unittest
from feature import double
class FeatureTests(unittest.TestCase):
    def test_double(self):
        self.assertEqual(double(3), 6)
        self.assertEqual(double(-2), -4)
"""
FEATURE_ID = "tests.test_feature.FeatureTests.test_double"


class FactoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "tests").mkdir()
        (self.root / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (self.root / "tests" / "test_base.py").write_text(BASE_TEST, encoding="utf-8")
        (self.root / ".gitignore").write_text(".factory/\n__pycache__/\n", encoding="utf-8")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Test Candidate", "-c", "user.email=test@example.test",
                 "commit", "-qm", "Initial fixture")
        self.factory = Factory(self.root)

    def git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.root, capture_output=True, text=True,
            check=True, timeout=30,
        ).stdout

    def start(self):
        run_id = self.factory.start("Add a locally tested feature", "Automated harness regression test")
        directory = self.root / "runs" / run_id
        write_json(directory / "plan.json", {
            "summary": "Add double behavior",
            "acceptance_criteria": [{"id": "AC1", "description": "Double positive and negative inputs"}],
            "assumptions": [], "local_stand_ins": [],
        })
        return run_id, directory

    def feature(self, directory, source="def double(value):\n    return value * 2\n"):
        (self.root / "feature.py").write_text(source, encoding="utf-8")
        (self.root / "tests" / "test_feature.py").write_text(FEATURE_TEST, encoding="utf-8")
        write_json(directory / "result.json", {
            "summary": "Implemented double behavior", "acceptance": {"AC1": [FEATURE_ID]},
            "open_items": [], "decisions": ["Local, deterministic implementation"],
        })

    def test_pass_requires_executed_checks_and_records_new_files(self):
        run_id, directory = self.start()
        self.feature(directory)
        report = self.factory.finish(run_id, "passed")
        self.assertEqual(report["status"], "passed")
        self.assertIn(FEATURE_ID, report["verification"]["passed"])
        self.assertIn("feature.py", {item["path"] for item in report["changes"]})
        self.assertIn("def double", (directory / "changes.patch").read_text(encoding="utf-8"))
        self.assertFalse(self.factory.state.exists())
        self.assertIsNone(report["usage"]["cost_usd"])

    def test_failed_checks_cannot_be_reported_as_passed(self):
        run_id, directory = self.start()
        self.feature(directory, "def double(value):\n    return value\n")
        with self.assertRaisesRegex(FactoryError, "verification failed"):
            self.factory.finish(run_id, "passed")
        self.assertFalse((directory / "report.json").exists())
        self.assertTrue(self.factory.state.exists())

    def test_missing_acceptance_test_cannot_pass(self):
        run_id, directory = self.start()
        self.feature(directory)
        result = json.loads((directory / "result.json").read_text(encoding="utf-8"))
        result["acceptance"]["AC1"] = ["tests.test_feature.FeatureTests.test_not_real"]
        write_json(directory / "result.json", result)
        with self.assertRaisesRegex(FactoryError, "actual passing tests"):
            self.factory.finish(run_id, "passed")

    def test_removed_baseline_test_cannot_pass(self):
        run_id, directory = self.start()
        self.feature(directory)
        (self.root / "tests" / "test_base.py").unlink()
        with self.assertRaisesRegex(FactoryError, "baseline tests"):
            self.factory.finish(run_id, "passed")

    def test_no_new_regression_test_cannot_pass(self):
        run_id, directory = self.start()
        write_json(directory / "result.json", {
            "summary": "Claims a change", "acceptance": {
                "AC1": ["tests.test_base.BaselineTests.test_existing_behavior"]},
            "open_items": [], "decisions": [],
        })
        with self.assertRaisesRegex(FactoryError, "new regression test"):
            self.factory.finish(run_id, "passed")

    def test_zero_discovered_tests_is_failure(self):
        (self.root / "tests" / "test_base.py").unlink()
        self.git("add", ".")
        self.git("-c", "user.name=Test Candidate", "-c", "user.email=test@example.test",
                 "commit", "-qm", "Remove fixture test")
        with self.assertRaisesRegex(FactoryError, "Baseline failed"):
            self.factory.start("A ticket")
        self.assertTrue(self.factory.state.exists())

    def test_blocker_requires_reason_and_prerequisite(self):
        run_id, directory = self.start()
        with self.assertRaisesRegex(FactoryError, "What is needed"):
            self.factory.finish(run_id, "blocked", reason="Missing document")
        report = self.factory.finish(
            run_id, "blocked", reason="Missing document", needs="A synthetic local datasheet",
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIsNone(report["verification"])
        self.assertIn("synthetic", report["needed"])
        self.assertTrue((directory / "REPORT.md").is_file())

    def test_dirty_repository_is_not_silently_committed(self):
        (self.root / "unrelated.txt").write_text("User work", encoding="utf-8")
        with self.assertRaisesRegex(FactoryError, "clean repository"):
            self.factory.start("A ticket")
        self.assertEqual((self.root / "unrelated.txt").read_text(encoding="utf-8"), "User work")

    def test_parallel_runs_and_finalized_rewrites_are_rejected(self):
        run_id, directory = self.start()
        with self.assertRaisesRegex(FactoryError, "Another run"):
            self.factory.start("Second ticket")
        self.factory.finish(run_id, "blocked", "Missing specification", "A local example")
        with self.assertRaisesRegex(FactoryError, "not the active run"):
            self.factory.finish(run_id, "blocked", "Rewrite", "Anything")

    def test_duplicate_acceptance_ids_are_rejected(self):
        run_id, directory = self.start()
        plan = json.loads((directory / "plan.json").read_text(encoding="utf-8"))
        plan["acceptance_criteria"].append(plan["acceptance_criteria"][0])
        write_json(directory / "plan.json", plan)
        with self.assertRaisesRegex(FactoryError, "unique"):
            self.factory.plan(run_id)

    def test_invalid_plan_json_has_a_visible_workflow_error(self):
        run_id, directory = self.start()
        (directory / "plan.json").write_text("{invalid", encoding="utf-8")
        with self.assertRaisesRegex(FactoryError, "Invalid JSON"):
            self.factory.plan(run_id)

    def test_application_ticket_cannot_change_factory_controls(self):
        run_id, directory = self.start()
        (self.root / "factory.py").write_text("# A replacement harness\n", encoding="utf-8")
        with self.assertRaisesRegex(FactoryError, "control file changed"):
            self.factory.finish(run_id, "blocked", "Missing input", "A specification")

    def test_skipped_test_is_not_acceptance_evidence(self):
        run_id, directory = self.start()
        self.feature(directory)
        skipped = FEATURE_TEST.replace(
            "    def test_double(self):",
            "    @unittest.skip('Not implemented')\n    def test_double(self):",
        )
        (self.root / "tests" / "test_feature.py").write_text(skipped, encoding="utf-8")
        with self.assertRaisesRegex(FactoryError, "actual passing tests"):
            self.factory.finish(run_id, "passed")

    def test_run_path_cannot_escape_repository(self):
        with self.assertRaisesRegex(FactoryError, "run ID"):
            self.factory.run_dir("..\\outside")


if __name__ == "__main__":
    unittest.main()
