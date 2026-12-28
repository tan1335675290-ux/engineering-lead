"""Check named build inputs around one trusted command. Python 3.9+, stdlib.

    python check_build.py [--junit NEW.xml] [--require-test NAME] FILE... -- CMD [ARGS...]

Only use an authorized command and its own local reports. No isolation: the
command inherits the caller's privileges, environment, and output streams.
A successful check says nothing about missing assertions or unlisted inputs.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

MAX_REPORT = 16 * 1024 * 1024


def fingerprint(files):
    """Include names and order without logging paths or contents."""
    combined = hashlib.sha256()
    for path in files:
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError("expected a regular file")
        piece = hashlib.sha256()
        with path.open("rb") as reader:
            for chunk in iter(lambda: reader.read(1024 * 1024), b""):
                piece.update(chunk)
        combined.update(hashlib.sha256(os.fsencode(path)).digest())
        combined.update(piece.digest())
    return combined.hexdigest()


def emit(status, **details):
    # Keep the final record separate even when a child omits its last newline.
    print("\n" + json.dumps(dict(status=status, **details), sort_keys=True), file=sys.stderr)


def tag(element):
    return element.tag.rsplit("}", 1)[-1]


def junit_summary(path, required):
    """Read a bounded JUnit subset. Trust the runner, never the aggregate alone."""
    meta = path.lstat()
    if not stat.S_ISREG(meta.st_mode) or not 0 < meta.st_size <= MAX_REPORT:
        raise ValueError("unsupported report")
    with path.open("rb") as src:
        raw = src.read(MAX_REPORT + 1)
    if len(raw) > MAX_REPORT or b"\0" in raw or b"<!DOCTYPE" in raw:
        raise ValueError("unsupported XML")
    root = ET.fromstring(raw.decode("utf-8-sig"))
    if tag(root) not in ("testsuite", "testsuites"):
        raise ValueError("not JUnit")
    seen, passed = Counter(), Counter()
    skipped = 0
    stack, totals = [root], {}
    suites = []
    while stack:
        suite = stack.pop()
        suites.append(suite)
        local_cases = local_skips = 0
        if any(int(suite.get(key, "0")) != 0 for key in ("errors", "failures")):
            return "suite_failed", {}
        for case in suite:
            kind = tag(case)
            if kind in ("testsuites", "testsuite"):
                stack.append(case)
            elif kind in ("error", "failure"):
                return "suite_failed", {}
            elif kind == "testcase":
                if tag(suite) != "testsuite" or not case.get("name", "").strip():
                    raise ValueError("invalid testcase")
                local_cases += 1
                name = case.get("name")
                seen[name] += 1
                flags = {tag(child) for child in case}
                if flags & {"failure", "error"}:
                    return "case_failed", {}
                if flags - {"properties", "system-out", "system-err", "skipped"}:
                    raise ValueError("unknown testcase element")
                status = case.get("status", "").lower()
                if "skipped" in flags or status in ("skipped", "notrun", "disabled", "ignored"):
                    skipped += 1
                    local_skips += 1
                elif status in ("", "run", "passed", "success", "ok"):
                    passed[name] += 1
                else:
                    raise ValueError("unsupported status")
            elif kind not in ("properties", "system-out", "system-err"):
                raise ValueError("unsupported suite element")
        totals[suite] = (local_cases, local_skips)
    # A truncated or inconsistent report is not evidence of all tests running.
    for suite in reversed(suites):
        cases, skips = totals[suite]
        for child in suite:
            if child in totals:
                cases += totals[child][0]
                skips += totals[child][1]
        totals[suite] = (cases, skips)
        if (int(suite.get("tests", cases)) != cases
                or int(suite.get("skipped", skips)) != skips):
            raise ValueError("inconsistent report totals")
    summary = dict(passed=sum(passed.values()), skipped=skipped, required=len(required))
    if not passed:
        return "no_passing_tests", summary
    if any(seen[name] != 1 or passed[name] != 1 for name in required):
        return "required_test_unverified", summary
    return "tests_ok", summary


def main(args):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--junit", type=Path, help="unused path for a new UTF-8 JUnit XML report")
    parser.add_argument("--require-test", action="append", default=[], metavar="NAME",
                        help="require a unique passing testcase name (repeatable)")
    parser.add_argument("files", type=Path, nargs="+")
    if "--" not in args:
        if args in (["-h"], ["--help"]):
            parser.print_help()
            return 0
        parser.error("missing -- before the command")
    split = args.index("--")
    opts = parser.parse_args(args[:split])
    cmd = args[split + 1:]
    required = set(opts.require_test)
    if not cmd or not cmd[0]:
        parser.error("supply a trusted, authorized command after --")
    if required and (opts.junit is None or any(not name.strip() for name in required)):
        parser.error("use --require-test with --junit and a nonempty test name")
    if opts.junit is not None and os.path.lexists(opts.junit):
        emit("report_exists")
        return 2
    try:
        before = fingerprint(opts.files)
    except (ValueError, OSError):
        emit("input_unavailable")
        return 2
    start = time.monotonic()
    try:
        result = subprocess.run(cmd, shell=False, check=False)
    except OSError:
        emit("command_unavailable", fingerprint=before)
        return 3
    report = dict(fingerprint=before, files=len(opts.files), exit_code=result.returncode,
                  seconds=round(time.monotonic() - start, 3))
    try:
        after = fingerprint(opts.files)
    except (ValueError, OSError):
        emit("inputs_lost", **report)
        return 4
    if after != before:
        emit("inputs_changed", **report)
        return 4
    if result.returncode:
        emit("command_failed", **report)
        return 1
    if opts.junit is None:
        emit("command_ok", **report)
        return 0
    try:
        status, counts = junit_summary(opts.junit, required)
    except (OSError, ValueError, ET.ParseError, LookupError):
        emit("invalid_or_missing_report", **report)
        return 5
    emit(status, **report, **counts)
    return 0 if status == "tests_ok" else 5


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
