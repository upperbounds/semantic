#!/usr/bin/env python3
"""Run the pinned W3C N3 Community Group syntax fixtures."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from conformance_support import checkout, command

SUITE_URL = "https://github.com/w3c/N3.git"
SUITE_REVISION = "1d29dea774d3e5a97883ebbc8ab033a176ac11b5"
BASE = "https://w3c.github.io/N3/tests/N3Tests/"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFT = "http://www.w3.org/ns/rdftest#"
MF = "http://www.w3.org/2001/sw/DataAccess/tests/test-manifest#"
TEST = "https://w3c.github.io/N3/tests/test.n3#"
PROJECT = Path(__file__).resolve().parent.parent


def read_manifest(binary, suite):
    result = command(binary, "convert", "--to", "jsonld", "--base", BASE + "manifest-parser.ttl", suite / "manifest-parser.ttl")
    if result.returncode:
        raise ValueError(f"could not read N3 fixture manifest: {result.stderr.strip()}")
    entries = defaultdict(dict)
    for node in json.loads(result.stdout):
        properties = entries[node["@id"]]
        for predicate, values in node.items():
            if predicate != "@id":
                properties.setdefault(predicate, []).extend(value["@id"] for value in values if "@id" in value)
    return [entry for entry in entries.values() if MF + "action" in entry]


def check_case(row, binary, suite, workspace):
    index, entry = row
    action, = entry[MF + "action"]
    if not action.startswith(BASE):
        return "failed", f"unexpected fixture location: {action}"
    name = action.removeprefix(BASE)
    kind, = entry[RDF + "type"]
    if RDFT + "Rejected" in entry.get(RDFT + "approval", []):
        return "rejected upstream", None
    if kind not in (TEST + "TestN3PositiveSyntax", TEST + "TestN3NegativeSyntax"):
        return "evaluation outside syntax suite", None

    source = suite / name
    base = ["--base", action] if source.suffix == ".n3" else []
    result = command(binary, "convert", "--to", "n3", *base, source)
    diagnostic = result.stderr.strip()
    parse_error = result.returncode == 1 and not result.stdout and re.match(
        rf"{re.escape(str(source))}:\d+:\d+: ", diagnostic
    )
    if name == "cwm_syntax/too-nested.n3":
        if parse_error and "N3 nesting exceeds 256 levels" in diagnostic:
            return "known depth limit", name
        return "failed", f"{name}: nesting behavior changed (exit {result.returncode}, {diagnostic!r})"
    if kind == TEST + "TestN3NegativeSyntax":
        if parse_error:
            return "negative", None
        return "failed", f"{name}: expected a parse error, got exit {result.returncode}, {diagnostic!r}"
    if result.returncode:
        return "failed", f"{name}: {diagnostic or f'exit {result.returncode}'}"
    normalized = workspace / f"{index}.n3"
    normalized.write_text(result.stdout, encoding="utf-8")
    check = command(binary, "validate", normalized)
    if check.returncode:
        return "failed", f"{name}: serialized output did not validate: {check.stderr.strip()}"
    return "positive", None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=PROJECT / "semantic", help="built semantic executable")
    parser.add_argument("--suite", type=Path, help=f"local W3C checkout at {SUITE_REVISION}; otherwise fetch it")
    parser.add_argument("--jobs", type=int, default=4, help="parallel cases (default: 4)")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    binary = args.binary.resolve()
    if not binary.is_file():
        parser.error(f"{binary} does not exist; run blood build or pass --binary")
    try:
        with TemporaryDirectory(prefix="semantic-n3-") as directory:
            workspace = Path(directory)
            suite = checkout(args.suite, workspace, SUITE_URL, SUITE_REVISION) / "N3Tests"
            cases = read_manifest(binary, suite)
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                results = list(pool.map(lambda row: check_case(row, binary, suite, workspace), enumerate(cases)))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"N3 conformance: {error}\n")
    counts = Counter(status for status, _ in results)
    for status, message in results:
        if message:
            print(f"{status}: {message}")
    print(
        f"W3C N3 syntax {SUITE_REVISION[:12]}: "
        f"{counts['positive']} positive round trips, {counts['negative']} expected errors, "
        f"{counts['rejected upstream']} rejected upstream, "
        f"{counts['evaluation outside syntax suite']} evaluation cases excluded, "
        f"{counts['known depth limit']} known depth limit, {counts['failed']} regressions"
    )
    return int(counts["failed"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
