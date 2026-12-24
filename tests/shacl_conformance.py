#!/usr/bin/env python3
"""Run selected W3C SHACL 1.0 fixtures against a built semantic binary."""

import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from conformance_support import checkout, command

SUITE_URL = "https://github.com/w3c/data-shapes.git"
SUITE_REVISION = "81ce3541fe862689146945a6b65abb50f60f2b00"
SUITE_DIRECTORY = "data-shapes-test-suite/tests"
PROJECT = Path(__file__).resolve().parent.parent
CASES = (
    "core/node/and-001.ttl",
    "core/node/and-002.ttl",
    "core/node/datatype-001.ttl",
    "core/node/datatype-002.ttl",
    "core/node/node-001.ttl",
    "core/node/not-001.ttl",
    "core/node/not-002.ttl",
    "core/node/or-001.ttl",
    "core/node/xone-001.ttl",
    "core/path/path-inverse-001.ttl",
    "core/path/path-sequence-001.ttl",
    "core/path/path-sequence-002.ttl",
    "core/path/path-sequence-duplicate-001.ttl",
    "core/property/and-001.ttl",
    "core/property/datatype-001.ttl",
    "core/property/datatype-002.ttl",
    "core/property/datatype-003.ttl",
    "core/property/node-001.ttl",
    "core/property/node-002.ttl",
    "core/property/not-001.ttl",
    "core/property/or-001.ttl",
)

PREFIX = """
PREFIX sh: <http://www.w3.org/ns/shacl#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
"""
REPORT = """
CONSTRUCT { ?item ?p ?o } WHERE {
    ?report a sh:ValidationReport .
    {
        ?report sh:result* ?item .
        ?item ?p ?o .
        FILTER (?p != sh:resultMessage)
    } UNION {
        ?report sh:result* / sh:resultPath ?path .
        ?path (sh:inversePath | rdf:first | rdf:rest)* ?item .
        ?item ?p ?o .
        FILTER (?p IN (sh:inversePath, rdf:first, rdf:rest))
    }
}
"""
INPUT = """
CONSTRUCT { ?s ?p ?o } WHERE {
    ?s ?p ?o .
    FILTER NOT EXISTS { ?report a sh:ValidationReport ; sh:result* ?s }
}
"""


def query(binary, source, text):
    result = command(binary, "query", source, "-e", PREFIX + text)
    result.check_returncode()
    return result.stdout


def check_case(binary, fixture, workspace):
    # These fixtures use the same document for data and shapes and embed the
    # expected report in it. Keep the report separate from the validation input.
    source = workspace / "input.ttl"
    expected = workspace / "expected.ttl"
    actual = workspace / "actual.ttl"
    source.write_text(query(binary, fixture, INPUT), encoding="utf-8")
    expected.write_text(query(binary, fixture, REPORT), encoding="utf-8")
    conforms = query(binary, expected, "ASK { [] a sh:ValidationReport ; sh:conforms true }") == "true\n"
    status = 0 if conforms else 1

    result = command(binary, "validate", source, "--shapes", source, "--format", "turtle")
    if result.returncode != status or result.stderr:
        raise ValueError(f"expected exit {status}, got {result.returncode}: {result.stderr.strip()}")
    actual.write_text(result.stdout, encoding="utf-8")
    # SHACL does not prescribe the wording of generated messages.
    actual.write_text(query(binary, actual, REPORT), encoding="utf-8")
    comparison = command(binary, "compare", expected, actual)
    if comparison.returncode != 0:
        raise ValueError(f"unexpected validation report: {comparison.stdout.strip()} {comparison.stderr.strip()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=PROJECT / "semantic", help="built semantic executable")
    parser.add_argument("--suite", type=Path, help=f"local W3C checkout at {SUITE_REVISION}; otherwise fetch it")
    args = parser.parse_args()
    binary = args.binary.resolve()
    if not binary.is_file():
        parser.error(f"{binary} does not exist; run blood build or pass --binary")
    failures = 0
    try:
        with TemporaryDirectory(prefix="semantic-shacl-") as temp:
            workspace = Path(temp)
            suite = checkout(args.suite, workspace, SUITE_URL, SUITE_REVISION, SUITE_DIRECTORY)
            for case in CASES:
                try:
                    check_case(binary, suite / case, workspace)
                except (ValueError, subprocess.CalledProcessError) as error:
                    failures += 1
                    detail = error.stderr.strip() if isinstance(error, subprocess.CalledProcessError) else str(error)
                    print(f"{case}: {detail or error}")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"SHACL conformance: {error}\n")
    print(f"W3C SHACL {SUITE_REVISION[:12]}: {len(CASES) - failures} passed, {failures} failed")
    return int(failures != 0)


if __name__ == "__main__":
    raise SystemExit(main())
