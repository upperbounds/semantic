#!/usr/bin/env python3
"""Run the pinned W3C SHACL 1.0 Core suite against a built semantic binary."""

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from conformance_support import checkout, command

SUITE_URL = "https://github.com/w3c/data-shapes.git"
SUITE_REVISION = "81ce3541fe862689146945a6b65abb50f60f2b00"
SUITE_DIRECTORY = "data-shapes-test-suite/tests"
PROJECT = Path(__file__).resolve().parent.parent
CASES = (
    "core/misc/deactivated-001.ttl",
    "core/misc/deactivated-002.ttl",
    "core/misc/message-001.ttl",
    "core/misc/severity-001.ttl",
    "core/misc/severity-002.ttl",
    "core/node/and-001.ttl",
    "core/node/and-002.ttl",
    "core/node/closed-001.ttl",
    "core/node/closed-002.ttl",
    "core/node/datatype-001.ttl",
    "core/node/datatype-002.ttl",
    "core/node/disjoint-001.ttl",
    "core/node/equals-001.ttl",
    "core/node/hasValue-001.ttl",
    "core/node/in-001.ttl",
    "core/node/languageIn-001.ttl",
    "core/node/maxExclusive-001.ttl",
    "core/node/maxInclusive-001.ttl",
    "core/node/maxLength-001.ttl",
    "core/node/minLength-001.ttl",
    "core/node/minExclusive-001.ttl",
    "core/node/minInclusive-001.ttl",
    "core/node/minInclusive-002.ttl",
    "core/node/minInclusive-003.ttl",
    "core/node/node-001.ttl",
    "core/node/not-001.ttl",
    "core/node/not-002.ttl",
    "core/node/or-001.ttl",
    "core/node/pattern-001.ttl",
    "core/node/pattern-002.ttl",
    "core/node/qualified-001.ttl",
    "core/node/xone-001.ttl",
    "core/path/path-alternative-001.ttl",
    "core/path/path-complex-002.ttl",
    "core/path/path-inverse-001.ttl",
    "core/path/path-oneOrMore-001.ttl",
    "core/path/path-sequence-001.ttl",
    "core/path/path-sequence-002.ttl",
    "core/path/path-sequence-duplicate-001.ttl",
    "core/path/path-strange-001.ttl",
    "core/path/path-strange-002.ttl",
    "core/path/path-zeroOrMore-001.ttl",
    "core/path/path-zeroOrOne-001.ttl",
    "core/property/and-001.ttl",
    "core/property/datatype-001.ttl",
    "core/property/datatype-002.ttl",
    "core/property/datatype-003.ttl",
    "core/property/disjoint-001.ttl",
    "core/property/equals-001.ttl",
    "core/property/hasValue-001.ttl",
    "core/property/in-001.ttl",
    "core/property/languageIn-001.ttl",
    "core/property/lessThan-001.ttl",
    "core/property/lessThan-002.ttl",
    "core/property/lessThanOrEquals-001.ttl",
    "core/property/maxExclusive-001.ttl",
    "core/property/maxInclusive-001.ttl",
    "core/property/maxLength-001.ttl",
    "core/property/minLength-001.ttl",
    "core/property/minExclusive-001.ttl",
    "core/property/minExclusive-002.ttl",
    "core/property/node-001.ttl",
    "core/property/node-002.ttl",
    "core/property/nodeKind-001.ttl",
    "core/property/not-001.ttl",
    "core/property/or-001.ttl",
    "core/property/pattern-001.ttl",
    "core/property/pattern-002.ttl",
    "core/property/qualifiedMinCountDisjoint-001.ttl",
    "core/property/qualifiedValueShape-001.ttl",
    "core/property/qualifiedValueShapesDisjoint-001.ttl",
    "core/property/uniqueLang-001.ttl",
    "core/property/uniqueLang-002.ttl",
    "core/targets/targetObjectsOf-001.ttl",
    "core/targets/targetSubjectsOf-001.ttl",
    "core/targets/targetSubjectsOf-002.ttl",
)

PREFIX = """
PREFIX sh: <http://www.w3.org/ns/shacl#>
PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
"""
REPORT = """
SELECT DISTINCT ?item ?p ?o ?part WHERE {
    ?report a sh:ValidationReport .
    {
        ?report sh:result* ?item .
        ?item ?p ?o .
        FILTER (?p != sh:resultMessage)
        BIND("report" AS ?part)
    } UNION {
        ?report sh:result* / sh:resultPath ?path .
        ?path (sh:inversePath | sh:alternativePath | sh:oneOrMorePath | sh:zeroOrMorePath | sh:zeroOrOnePath |
            rdf:first | rdf:rest)* ?item .
        ?item ?p ?o .
        FILTER (?p IN (sh:inversePath, sh:alternativePath, sh:oneOrMorePath, sh:zeroOrMorePath, sh:zeroOrOnePath,
            rdf:first, rdf:rest))
        BIND("path" AS ?part)
    }
}
"""
SH = "http://www.w3.org/ns/shacl#"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RESULT_PATH = f"<{SH}resultPath>"
FIRST = f"<{RDF}first>"
REST = f"<{RDF}rest>"
NIL = f"<{RDF}nil>"
PATH_OPERATORS = {
    f"<{SH}{name}>": name for name in (
        "inversePath", "alternativePath", "oneOrMorePath", "zeroOrMorePath", "zeroOrOnePath"
    )
}
INPUT = """
CONSTRUCT { ?s ?p ?o } WHERE {
    ?s ?p ?o .
    FILTER NOT EXISTS { ?report a sh:ValidationReport ; sh:result* ?s }
}
"""
GRAPHS = """
PREFIX mf: <http://www.w3.org/2001/sw/DataAccess/tests/test-manifest#>
PREFIX sht: <http://www.w3.org/ns/shacl-test#>
SELECT ?data ?shapes WHERE {
    ?test a sht:Validate ; mf:action [ sht:dataGraph ?data ; sht:shapesGraph ?shapes ] .
}
"""
INCLUDES = """
PREFIX mf: <http://www.w3.org/2001/sw/DataAccess/tests/test-manifest#>
SELECT ?file WHERE { [] a mf:Manifest ; mf:include ?file }
"""


def query(binary, source, text):
    result = command(binary, "query", source, "-e", PREFIX + text)
    result.check_returncode()
    return result.stdout


def select(binary, source, text):
    inputs = command(binary, "query", source, "--format", "json", "-e", text)
    inputs.check_returncode()
    return json.loads(inputs.stdout)["results"]["bindings"]


def local_path(binding, directory):
    uri = urlsplit(binding["value"])
    path = Path(unquote(uri.path)).resolve()
    if uri.scheme != "file" or uri.netloc or not path.is_relative_to(directory.resolve()):
        raise ValueError(f"expected a local fixture path under {directory}")
    return path


def all_core_cases(binary, core):
    pending = [core / "manifest.ttl"]
    seen = set()
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        includes = select(binary, current, INCLUDES)
        if includes:
            pending.extend(local_path(row["file"], core) for row in includes)
        else:
            yield current


def path_tree(node, definitions, parents=()):
    """Represent the path syntax as a tree, ignoring sharing of syntax nodes."""
    if node.startswith("<"):
        return ("predicate", node)
    if not node.startswith("_:") or node in parents or len(parents) >= 128:
        raise ValueError(f"invalid or recursive report path: {node}")
    parents = (*parents, node)
    entries = definitions.get(node, [])
    if len(entries) == 1 and entries[0][0] in PATH_OPERATORS:
        predicate, operand = entries[0]
        operator = PATH_OPERATORS[predicate]
        if operator == "alternativePath":
            return (operator, path_members(operand, definitions, parents))
        return (operator, path_tree(operand, definitions, parents))
    return ("sequence", path_members(node, definitions, parents))


def path_members(node, definitions, parents):
    members = []
    visited = set()
    while node != NIL:
        if node in visited:
            raise ValueError(f"cyclic report path list: {node}")
        visited.add(node)
        entries = definitions.get(node, [])
        first = [value for predicate, value in entries if predicate == FIRST]
        rest = [value for predicate, value in entries if predicate == REST]
        if len(first) != 1 or len(rest) != 1:
            raise ValueError(f"incomplete report path list: {node}")
        members.append(path_tree(first[0], definitions, parents))
        node = rest[0]
    if len(members) < 2:
        raise ValueError("a report path list must have at least two members")
    return members


def normalized_report(binary, source, keep_messages):
    query_text = REPORT if not keep_messages else REPORT.replace("FILTER (?p != sh:resultMessage)", "")
    result = command(binary, "query", source, "--format", "tsv", "-e", PREFIX + query_text)
    result.check_returncode()
    rows = result.stdout.removesuffix("\n").split("\n")
    if rows[0] != "?item\t?p\t?o\t?part":
        raise ValueError("unexpected report query columns")
    definitions = {}
    report = []
    for row in rows[1:]:
        # Bound SPARQL TSV cells are Turtle terms, with tabs and line breaks escaped.
        subject, predicate, value, part = row.split("\t")
        if part == '"path"':
            definitions.setdefault(subject, []).append((predicate, value))
        else:
            report.append((subject, predicate, value))
    output = []
    for subject, predicate, value in report:
        if predicate == RESULT_PATH and value.startswith("_:"):
            value = json.dumps(json.dumps(path_tree(value, definitions)))
        output.append(f"{subject} {predicate} {value} .\n")
    return "".join(output)


def check_case(binary, fixture, workspace):
    bindings = select(binary, fixture, GRAPHS)
    if len(bindings) != 1:
        raise ValueError("expected one validation action")
    source = workspace / "input.ttl"
    graphs = {}
    for name in ("data", "shapes"):
        path = local_path(bindings[0][name], fixture.parent)
        graphs[name] = source if path == fixture.resolve() else path
    if source in graphs.values():
        # Some fixtures embed the expected report alongside the input graph.
        source.write_text(query(binary, fixture, INPUT), encoding="utf-8")
    expected = workspace / "expected.ttl"
    actual = workspace / "actual.ttl"
    # Generated messages are implementation-specific, but the custom message
    # case requires exact preservation, including its language tag.
    keep_messages = fixture.name == "message-001.ttl"
    expected.write_text(normalized_report(binary, fixture, keep_messages), encoding="utf-8")
    conforms = query(binary, expected, "ASK { [] a sh:ValidationReport ; sh:conforms true }") == "true\n"
    status = 0 if conforms else 1

    result = command(binary, "validate", "--quiet", graphs["data"], "--shapes", graphs["shapes"], "--format", "turtle")
    if result.returncode != status or result.stderr:
        raise ValueError(f"expected exit {status}, got {result.returncode}: {result.stderr.strip()}")
    actual.write_text(result.stdout, encoding="utf-8")
    actual.write_text(normalized_report(binary, actual, keep_messages), encoding="utf-8")
    comparison = command(binary, "compare", expected, actual)
    if comparison.returncode != 0:
        raise ValueError(f"unexpected validation report: {comparison.stdout.strip()} {comparison.stderr.strip()}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=PROJECT / "semantic", help="built semantic executable")
    parser.add_argument("--suite", type=Path, help=f"local W3C checkout at {SUITE_REVISION}; otherwise fetch it")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--all-core", action="store_true", help="run every fixture listed in the SHACL Core manifest (default)")
    scope.add_argument("--selected", action="store_true", help="run the smaller regression selection")
    args = parser.parse_args()
    binary = args.binary.resolve()
    if not binary.is_file():
        parser.error(f"{binary} does not exist; run blood build or pass --binary")
    failures = 0
    try:
        with TemporaryDirectory(prefix="semantic-shacl-") as temp:
            workspace = Path(temp)
            suite = checkout(args.suite, workspace, SUITE_URL, SUITE_REVISION, SUITE_DIRECTORY).resolve()
            cases = [suite / case for case in CASES] if args.selected else sorted(all_core_cases(binary, suite / "core"))
            for case in cases:
                try:
                    check_case(binary, case, workspace)
                except (ValueError, subprocess.SubprocessError) as error:
                    failures += 1
                    detail = error.stderr.strip() if isinstance(error, subprocess.CalledProcessError) else str(error)
                    print(f"{case.relative_to(suite)}: {detail or error}")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"SHACL conformance: {error}\n")
    print(f"W3C SHACL {SUITE_REVISION[:12]}: {len(cases) - failures} passed, {failures} failed")
    return int(failures != 0)


if __name__ == "__main__":
    raise SystemExit(main())
