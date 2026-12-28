"""Black-box checks for scripts/check_build.py. All build inputs are temporary."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


DEFAULT = Path(__file__).resolve().parents[1] / "scripts" / "check_build.py"
CHECK_BUILD = Path(os.environ.get("CHECK_BUILD", DEFAULT)).resolve()
JUNIT = ("--junit", "results.xml")
REQUIRED = ("--require-test", "add(2,0)", "--require-test", "add(2,3)")

# Only the child runner knows how to evaluate the examples. The wrapper sees XML.
RUNNER = """
import xml.etree.ElementTree as ET
from addition import add

suite = ET.Element("testsuite", name="addition")
for b, expected in cases:
    case = ET.SubElement(suite, "testcase", name=f"add(2,{b})", classname="Addition")
    if expected is None:
        ET.SubElement(case, "skipped")
    elif add(2, b) != expected:
        ET.SubElement(case, "failure", message="unexpected sum")
suite.set("tests", str(len(suite)))
for attr, tag in [("skipped", "skipped"), ("failures", "failure"), ("errors", "error")]:
    suite.set(attr, str(len(suite.findall("testcase/" + tag))))
ET.ElementTree(suite).write("results.xml", encoding="utf-8")
"""


def runner(*cases):
    return f"cases = {cases!r}\n" + RUNNER


class CheckBuildTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.report = self.root / "results.xml"
        (self.root / "addition.py").write_text("def add(a, b): return a + b\n", encoding="utf-8")

    def check(self, code, *options):
        result = subprocess.run(
            [sys.executable, str(CHECK_BUILD), *options, "addition.py", "--",
             sys.executable, "-B", "-c", "from pathlib import Path\n" + code],
            cwd=self.root, capture_output=True, text=True, timeout=15,
        )
        lines = result.stderr.strip().splitlines()
        self.assertTrue(lines, result)
        try:
            json.loads(lines[-1])
        except ValueError:
            self.fail(f"Expected JSON on the final stderr line: {result!r}")
        return result.returncode

    def test_exit_status(self):
        for status in (0, 1):
            with self.subTest(status=status):
                self.assertEqual(self.check(f"raise SystemExit({status})"), status)

    def test_changed_or_deleted_input(self):
        for action in ("write_bytes(b'changed')", "unlink()"):
            with self.subTest(action=action):
                self.assertEqual(self.check(f"Path('addition.py').{action}"), 4)

    def test_existing_report_is_preserved(self):
        self.report.write_bytes(b"prior report")
        self.assertNotEqual(self.check(runner((0, 2), (3, 5)), *JUNIT), 0)
        self.assertEqual(self.report.read_bytes(), b"prior report")

    def test_unusable_reports(self):
        for label, code in {
            "missing": "pass",
            "empty file": "Path('results.xml').touch()",
            "malformed": "Path('results.xml').write_bytes(b'<testsuite>')",
            "wrong format": "Path('results.xml').write_bytes(b'<other/>')",
            "zero tests": runner(),
            "all skipped": runner((0, None), (3, None)),
            "failure despite zero exit": runner((0, 2), (3, 99)),
        }.items():
            with self.subTest(label=label):
                self.report.unlink(missing_ok=True)
                self.assertNotEqual(self.check(code, *JUNIT), 0)

    def test_each_required_example_must_pass(self):
        for cases in [((0, 2),), ((3, 5),), ((0, None), (3, 5))]:
            with self.subTest(cases=cases):
                self.report.unlink(missing_ok=True)
                self.assertNotEqual(self.check(runner(*cases), *JUNIT, *REQUIRED), 0)

    def test_rejects_weak_evidence_even_when_broken_add_passes_a_case(self):
        (self.root / "addition.py").write_text("def add(a, b): return a - b\n", encoding="utf-8")
        self.assertEqual(self.check(runner((0, 2)), *JUNIT), 0)
        self.report.unlink()
        self.assertEqual(self.check(runner((0, 2)), *JUNIT, *REQUIRED), 5)
        self.report.unlink()
        self.assertEqual(self.check(runner((0, 2), (3, 5)), *JUNIT, *REQUIRED), 5)

    def test_nested_suite_and_unreliable_totals(self):
        xml = '<testsuite tests="1"><testcase name="sum"/></testsuite>'
        for tests, status in [(1, 0), (2, 5)]:
            with self.subTest(tests=tests):
                self.report.unlink(missing_ok=True)
                body = f'<testsuites tests="{tests}">{xml}</testsuites>'
                code = f"Path('results.xml').write_text({body!r}, encoding='utf-8')"
                self.assertEqual(self.check(code, *JUNIT, "--require-test", "sum"), status)

    def test_ambiguous_names_are_rejected(self):
        self.assertEqual(self.check(runner((0, 2), (3, 5), (3, 5)), *JUNIT, *REQUIRED), 5)

    def test_both_examples_pass(self):
        self.assertEqual(self.check(runner((0, 2), (3, 5)), *JUNIT, *REQUIRED), 0)


if __name__ == "__main__":
    unittest.main()
