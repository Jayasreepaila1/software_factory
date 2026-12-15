"""Local evidence harness for an editor-agent-operated software factory."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
import uuid
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parent
CHECK_TIMEOUT_SECONDS = 300
CONTROLS = (
    "factory.py",
    "tests/test_factory.py",
    "AGENTS.md",
    ".github/copilot-instructions.md",
    ".github/skills/factory/SKILL.md",
    ".github/prompts/factory.prompt.md",
)


class FactoryError(ValueError):
    """A visible workflow/precondition failure."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def read_json(path: Path) -> dict:
    if not path.is_file():
        raise FactoryError(f"Missing file: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise FactoryError(f"Invalid JSON in {path}: {error.msg} at line {error.lineno}") from error
    if not isinstance(value, dict):
        raise FactoryError(f"Expected a JSON object in {path}")
    return value


def require_text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FactoryError(f"{label} must be a nonempty string")
    return value


def require_strings(value: object, label: str) -> list[str]:
    if not isinstance(value, list):
        raise FactoryError(f"{label} must be a list of strings")
    return [require_text(item, label) for item in value]


class Factory:
    def __init__(self, root: Path = ROOT):
        self.root = root.resolve()
        self.state = self.root / ".factory" / "active.json"

    def git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", "--no-pager", *args], cwd=self.root, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=30, check=False,
        )
        if result.returncode:
            raise FactoryError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
        return result.stdout

    def snapshot(self) -> dict[str, str]:
        files = self.git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
        snapshot = {}
        for name in sorted(set(files.split("\0")) - {""}):
            relative = Path(name)
            if relative.parts[0] in {"runs", ".factory"}:
                continue
            path = self.root / relative
            if not path.resolve().is_relative_to(self.root):
                raise FactoryError(f"Repository file points outside the repository: {name}")
            if path.is_file():
                snapshot[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        return snapshot

    def run_dir(self, run_id: str) -> Path:
        if not run_id or Path(run_id).name != run_id or "/" in run_id or "\\" in run_id:
            raise FactoryError("Use the run ID, not a path")
        directory = self.root / "runs" / run_id
        if not directory.resolve().is_relative_to((self.root / "runs").resolve()):
            raise FactoryError("Run directory leaves the repository")
        read_json(directory / "context.json")
        return directory

    def active_run(self, run_id: str) -> Path:
        directory = self.run_dir(run_id)
        if not self.state.is_file() or read_json(self.state).get("run_id") != run_id:
            raise FactoryError("This is not the active run; finalized evidence is immutable")
        return directory

    def check(self, directory: Path, label: str) -> dict:
        checks = directory / "checks"
        checks.mkdir(exist_ok=True)
        sequence = len(list(checks.glob("*.json"))) + 1
        output = checks / f"{sequence:02d}-{label}.json"
        log = output.with_suffix(".log")
        started = time.perf_counter()
        before = self.snapshot()
        command = [
            sys.executable, str(Path(__file__).resolve()), "_tests",
            "--root", str(self.root), "--output", str(output),
        ]
        try:
            completed = subprocess.run(
                command, cwd=self.root, capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=CHECK_TIMEOUT_SECONDS, check=False,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )
        except subprocess.TimeoutExpired as error:
            def decoded(value: str | bytes | None) -> str:
                return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value or ""

            log.write_text(decoded(error.stdout) + decoded(error.stderr), encoding="utf-8")
            result = {"success": False, "test_count": 0, "passed": [], "failed": [],
                      "skipped": [], "error": f"Test process exceeded {CHECK_TIMEOUT_SECONDS} seconds",
                      "exit_code": None}
        else:
            log.write_text(completed.stdout + completed.stderr, encoding="utf-8")
            if output.is_file():
                result = read_json(output)
            else:
                result = {"success": False, "test_count": 0, "passed": [], "failed": [],
                          "skipped": [], "error": "Test process produced no machine-readable result"}
            result["exit_code"] = completed.returncode
            result["success"] = bool(
                result.get("success") and completed.returncode == 0 and result.get("test_count", 0) > 0
            )
        result["duration_seconds"] = round(time.perf_counter() - started, 3)
        result["command"] = command
        result["source_unchanged_during_checks"] = before == self.snapshot()
        result["success"] = bool(result["success"] and result["source_unchanged_during_checks"])
        write_json(output, result)
        print(f"{label}: {'PASS' if result['success'] else 'FAIL'}; "
              f"{result['test_count']} tests; log: {log.relative_to(self.root)}")
        return result

    def start(self, ticket: str, engine: str = "VS Code Copilot Agent") -> str:
        require_text(ticket, "Ticket")
        require_text(engine, "Engine")
        if len(ticket.encode("utf-8")) > 65536:
            raise FactoryError("Ticket exceeds the 64 KiB intake limit")
        if self.state.exists():
            raise FactoryError("Another run is active; finish or report it before starting another")
        repository = Path(self.git("rev-parse", "--show-toplevel").strip()).resolve()
        if repository != self.root:
            raise FactoryError("factory.py must be at the repository root")
        baseline_commit = self.git("rev-parse", "HEAD").strip()
        if self.git("status", "--porcelain", "--untracked-files=normal").strip():
            raise FactoryError("Start requires a clean repository. Review and commit relevant work first")
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        directory = self.root / "runs" / run_id
        directory.mkdir(parents=True)
        (directory / "ticket.txt").write_text(ticket, encoding="utf-8")
        snapshot = self.snapshot()
        write_json(directory / "context.json", {
            "run_id": run_id, "started_at": utc_now(), "started_epoch": time.time(),
            "baseline_commit": baseline_commit, "engine": engine,
            "python": sys.version.split()[0], "baseline_files": snapshot,
        })
        self.state.parent.mkdir(exist_ok=True)
        with self.state.open("x", encoding="utf-8") as active:
            json.dump({"run_id": run_id}, active)
        print(f"RUN_ID={run_id}", flush=True)
        baseline = self.check(directory, "baseline")
        write_json(directory / "baseline.json", baseline)
        if not baseline["success"]:
            raise FactoryError(f"Baseline failed. Evidence saved in runs/{run_id}; do not claim a green run")
        return run_id

    def plan(self, run_id: str) -> dict:
        directory = self.active_run(run_id)
        plan = read_json(directory / "plan.json")
        require_text(plan.get("summary"), "Plan summary")
        require_strings(plan.get("assumptions"), "Assumptions")
        require_strings(plan.get("local_stand_ins"), "Local stand-ins")
        criteria = plan.get("acceptance_criteria")
        if not isinstance(criteria, list) or not criteria:
            raise FactoryError("Plan needs at least one acceptance criterion")
        ids = []
        for criterion in criteria:
            if not isinstance(criterion, dict):
                raise FactoryError("Each acceptance criterion must be an object")
            ids.append(require_text(criterion.get("id"), "Criterion ID"))
            require_text(criterion.get("description"), "Criterion description")
        if len(ids) != len(set(ids)):
            raise FactoryError("Acceptance criterion IDs must be unique")
        return plan

    def verify(self, run_id: str) -> dict:
        self.plan(run_id)
        return self.check(self.active_run(run_id), "verify")

    def patch(self, directory: Path, changed: list[dict]) -> None:
        patch = self.git(
            "diff", "--binary", "--no-ext-diff", "HEAD", "--", ".",
            ":(exclude)runs", ":(exclude).factory",
        )
        for item in changed:
            if item["change"] != "added":
                continue
            path = self.root / item["path"]
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                patch += f"\nBinary file added: {item['path']} ({item['sha256']})\n"
            else:
                patch += "".join(difflib.unified_diff(
                    [], text.splitlines(keepends=True), fromfile="/dev/null",
                    tofile="b/" + item["path"],
                ))
        (directory / "changes.patch").write_text(patch, encoding="utf-8")

    def finish(self, run_id: str, status: str, reason: str = "", needs: str = "") -> dict:
        directory = self.active_run(run_id)
        context = read_json(directory / "context.json")
        current = self.snapshot()
        for path in CONTROLS:
            if context["baseline_files"].get(path) != current.get(path):
                raise FactoryError(f"Factory control file changed during application ticket: {path}")
        result = {"summary": reason, "acceptance": {}, "open_items": [], "decisions": []}
        final_check = None
        if status == "passed":
            plan = self.plan(run_id)
            result = read_json(directory / "result.json")
            require_text(result.get("summary"), "Result summary")
            require_strings(result.get("open_items"), "Open items")
            require_strings(result.get("decisions"), "Decisions")
            acceptance = result.get("acceptance")
            expected = {item["id"] for item in plan["acceptance_criteria"]}
            if not isinstance(acceptance, dict) or set(acceptance) != expected:
                raise FactoryError("Result must map exactly every planned acceptance criterion to tests")
            final_check = self.check(directory, "final")
            baseline = read_json(directory / "baseline.json")
            if not baseline["success"] or not final_check["success"]:
                raise FactoryError("Cannot pass: baseline or final verification failed; inspect checks")
            passed = set(final_check["passed"])
            if not set(baseline["passed"]).issubset(passed):
                raise FactoryError("Cannot pass: baseline tests were removed, renamed, or skipped")
            mapped = set()
            for criterion, tests in acceptance.items():
                tests = require_strings(tests, f"Tests for {criterion}")
                if not tests or not set(tests).issubset(passed):
                    raise FactoryError(f"{criterion} must reference actual passing tests, not skipped/missing tests")
                mapped.update(tests)
            if not mapped.difference(baseline["passed"]):
                raise FactoryError("Cannot pass: acceptance evidence must include a new regression test")
        elif status in {"blocked", "failed"}:
            require_text(reason, "Reason")
            require_text(needs, "What is needed")
        else:
            raise FactoryError("Status must be passed, blocked, or failed")

        current = self.snapshot()
        baseline_files = context["baseline_files"]
        changes = [
            {"path": name,
             "change": "added" if name not in baseline_files else "deleted" if name not in current else "modified",
             "sha256": current.get(name)}
            for name in sorted(set(baseline_files) | set(current))
            if baseline_files.get(name) != current.get(name)
        ]
        self.patch(directory, changes)
        usage_paths = [directory / "ticket.txt", directory / "plan.json", directory / "result.json",
                       directory / "changes.patch", *sorted((directory / "checks").glob("*.log"))]
        usage_paths.extend(self.root / path for path in CONTROLS)
        visible_characters = sum(
            len(path.read_text(encoding="utf-8")) for path in usage_paths if path.is_file()
        )
        report = {
            "run_id": run_id, "status": status, "engine": context["engine"],
            "baseline_commit": context["baseline_commit"], "started_at": context["started_at"],
            "finished_at": utc_now(), "elapsed_seconds": round(time.time() - context["started_epoch"], 3),
            "result": result, "reason": reason if status != "passed" else None,
            "needed": needs if status != "passed" else None, "changes": changes,
            "verification": final_check,
            "usage": {
                "method": "Saved-text proxy: ceil(retained characters / 4), not provider metering",
                "retained_characters": visible_characters,
                "estimated_saved_text_tokens": math.ceil(visible_characters / 4),
                "billed_tokens": None, "cost_usd": None,
                "limitation": "Excludes unretained context, thinking, tool traffic, caching and retries; not a billing estimate",
            },
        }
        write_json(directory / "report.json", report)
        checks_text = (
            f"{final_check['test_count']} tests executed; exit {final_check['exit_code']}"
            if final_check else "No successful final verification claimed"
        )
        lines = [
            f"# Run {run_id}", "", f"- Status: **{status.upper()}**",
            f"- Engine: {context['engine']}", f"- Baseline: `{context['baseline_commit']}`",
            f"- Elapsed: {report['elapsed_seconds']} seconds (wall time, including pauses)",
            f"- Checks: {checks_text}",
            f"- Saved-text token proxy: {report['usage']['estimated_saved_text_tokens']} (characters / 4)",
            "- Actual provider tokens and dollar cost: not exposed; no billing claim",
            "", "## Result", "", result["summary"], "",
            "## Acceptance evidence", "",
        ]
        for criterion, tests in result["acceptance"].items():
            lines.append(f"- {criterion}: " + ", ".join(f"`{test}`" for test in tests))
        lines.extend(["", "## Changes", ""])
        lines.extend(f"- {item['change']}: `{item['path']}`" for item in changes)
        lines.extend(["", "## Open items / prerequisites", ""])
        lines.extend(f"- {item}" for item in result["open_items"])
        if needs:
            lines.append(f"- Needed: {needs}")
        if not result["open_items"] and not needs:
            lines.append("- No blocking items reported. See plan assumptions and local stand-ins.")
        lines.extend(["", "## Usage limitation", "", report["usage"]["limitation"], ""])
        (directory / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
        self.state.unlink()
        print(f"{status.upper()}: {directory / 'REPORT.md'}")
        return report


def test_worker(root: Path, output: Path) -> int:
    root = root.resolve()
    sys.path.insert(0, str(root))

    class EvidenceResult(unittest.TextTestResult):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.passed_ids: list[str] = []

        def addSuccess(self, test):
            super().addSuccess(test)
            self.passed_ids.append(test.id())

    suite = unittest.defaultTestLoader.discover(str(root / "tests"), top_level_dir=str(root))
    result = unittest.TextTestRunner(verbosity=2, resultclass=EvidenceResult).run(suite)
    success = result.wasSuccessful() and result.testsRun > 0
    write_json(output, {
        "success": success, "test_count": result.testsRun,
        "passed": result.passed_ids,
        "failed": [test.id() for test, _ in result.failures + result.errors],
        "skipped": [test.id() for test, _ in result.skipped],
    })
    return 0 if success else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start", help="Record a plain-text ticket and run the baseline")
    source = start.add_mutually_exclusive_group(required=True)
    source.add_argument("--ticket", type=Path)
    source.add_argument("--text")
    start.add_argument("--engine", default="VS Code Copilot Agent")
    for name in ("plan", "verify", "finish"):
        command = commands.add_parser(name)
        command.add_argument("--run", required=True)
        if name == "finish":
            command.add_argument("--status", choices=("passed", "blocked", "failed"), required=True)
            command.add_argument("--reason", default="")
            command.add_argument("--needs", default="")
    worker = commands.add_parser("_tests", help=argparse.SUPPRESS)
    worker.add_argument("--root", type=Path, required=True)
    worker.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "_tests":
            return test_worker(args.root, args.output)
        factory = Factory()
        if args.command == "start":
            ticket = args.ticket.read_text(encoding="utf-8") if args.ticket else args.text
            factory.start(ticket, args.engine)
        elif args.command == "plan":
            plan = factory.plan(args.run)
            print(f"PLAN VALID: {len(plan['acceptance_criteria'])} acceptance criteria")
        elif args.command == "verify":
            return 0 if factory.verify(args.run)["success"] else 1
        else:
            factory.finish(args.run, args.status, args.reason, args.needs)
    except (FactoryError, OSError, subprocess.SubprocessError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
