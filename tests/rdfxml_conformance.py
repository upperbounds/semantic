#!/usr/bin/env python3
"""Run every case in the pinned W3C RDF/XML manifest against a built semantic binary."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from conformance_support import checkout, command

SUITE_URL = "https://github.com/w3c/rdf-tests.git"
SUITE_REVISION = "d50a26826f57e04c356d5c30f47fc03125d2a370"
DIRECTORY = "rdf/rdf11/rdf-xml"
BASE = f"https://w3c.github.io/rdf-tests/{DIRECTORY}/"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFT = "http://www.w3.org/ns/rdftest#"
MF = "http://www.w3.org/2001/sw/DataAccess/tests/test-manifest#"
PROJECT = Path(__file__).resolve().parent.parent

# Cases that do not give the expected result, with the reason. A case that starts to pass fails
# the run, so that its entry is removed.
KNOWN_GAPS = {}


def read_manifest(binary, suite):
    result = command(binary, "convert", "--to", "jsonld", "--base", BASE + "manifest.ttl", suite / "manifest.ttl")
    if result.returncode:
        raise ValueError(f"could not read the RDF/XML manifest: {result.stderr.strip()}")
    nodes = {}
    for node in json.loads(result.stdout):
        nodes.setdefault(node["@id"], {}).update(node)
    entry = nodes[BASE + "manifest.ttl"][MF + "entries"][0]
    if "@list" in entry:
        return [nodes[item["@id"]] for item in entry["@list"]]
    cases = []
    cell = entry["@id"]
    while cell != RDF + "nil":
        cases.append(nodes[nodes[cell][RDF + "first"][0]["@id"]])
        cell = nodes[cell][RDF + "rest"][0]["@id"]
    return cases


def local_name(url):
    if not url.startswith(BASE):
        raise ValueError(f"unexpected fixture location: {url}")
    return url.removeprefix(BASE)


def run_case(case, binary, suite, output):
    """Return the kind of case, and why it failed or None."""
    kind, = (value["@id"] if isinstance(value, dict) else value for value in case.get("@type") or case[RDF + "type"])
    action = case[MF + "action"][0]["@id"]
    source = suite / local_name(action)
    result = command(binary, "convert", "--from", "rdfxml", "--to", "ntriples", "--base", action, source)
    diagnostic = result.stderr.strip()
    if kind == RDFT + "TestXMLNegativeSyntax":
        if result.returncode == 1 and not result.stdout and re.match(rf"{re.escape(str(source))}:\d+:\d+: ", diagnostic):
            return "negative", None
        return "negative", f"expected a parse error, got exit {result.returncode}, {diagnostic!r}"
    if kind != RDFT + "TestXMLEval":
        raise ValueError(f"unexpected test type: {kind}")
    if result.returncode:
        return "positive", diagnostic or f"exit {result.returncode}"
    output.write_text(result.stdout, encoding="utf-8")
    expected = suite / local_name(case[MF + "result"][0]["@id"])
    check = command(binary, "compare", output, expected)
    if check.returncode:
        return "positive", f"unexpected RDF output; {' '.join((check.stdout + check.stderr).split())}"
    return "positive", None


def check_case(row, binary, suite, workspace):
    index, case = row
    name = case["@id"].partition("#")[2]
    kind, problem = run_case(case, binary, suite, workspace / f"{index}.nt")
    if name in KNOWN_GAPS:
        if problem:
            return "known gap", f"{name}: {KNOWN_GAPS[name]}"
        return "failed", f"{name}: now passes; remove it from KNOWN_GAPS"
    return ("failed", f"{name}: {problem}") if problem else (kind, None)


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
        with TemporaryDirectory(prefix="semantic-rdfxml-") as directory:
            workspace = Path(directory)
            suite = checkout(args.suite, workspace, SUITE_URL, SUITE_REVISION, DIRECTORY)
            cases = read_manifest(binary, suite)
            unknown = KNOWN_GAPS.keys() - {case["@id"].partition("#")[2] for case in cases}
            if unknown:
                raise ValueError(f"KNOWN_GAPS refers to unknown cases: {sorted(unknown)}")
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                results = list(pool.map(lambda row: check_case(row, binary, suite, workspace), enumerate(cases)))
    except (KeyError, OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"RDF/XML conformance: {error!r}\n")
    counts = Counter(status for status, _ in results)
    for status, message in results:
        if message:
            print(f"{status}: {message}")
    print(
        f"W3C RDF/XML {SUITE_REVISION[:12]}: {len(cases)} cases, {counts['positive']} positive, "
        f"{counts['negative']} expected errors, {counts['known gap']} known gaps, {counts['failed']} regressions"
    )
    return int(counts["failed"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
