#!/usr/bin/env python3
"""Run selected W3C SPARQL fixtures at a pinned revision (requires RDFLib 7.6+)."""

import argparse
from collections import Counter
from ctypes import c_float
import csv
from decimal import Decimal
from io import BytesIO, StringIO
import json
import logging
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import quote

from conformance_support import checkout, command

try:
    import rdflib as rdf
    from rdflib.compare import isomorphic
    from rdflib.plugins import sparql as rdf_sparql
    from rdflib.query import Result
    from rdflib.util import from_n3
except ImportError:
    sys.exit("SPARQL conformance requires RDFLib 7.6 or later (python3 -m pip install 'rdflib>=7.6').")

SUITE_URL = "https://github.com/w3c/rdf-tests.git"
SUITE_REVISION = "d50a26826f57e04c356d5c30f47fc03125d2a370"
BASE = "https://w3c.github.io/rdf-tests/sparql/"
MF = rdf.Namespace("http://www.w3.org/2001/sw/DataAccess/tests/test-manifest#")
QT = rdf.Namespace("http://www.w3.org/2001/sw/DataAccess/tests/test-query#")
RS = rdf.Namespace("http://www.w3.org/2001/sw/DataAccess/tests/result-set#")
UT = rdf.Namespace("http://www.w3.org/2009/sparql/tests/test-update#")
UPDATE_FOLDERS = (
    "add", "basic-update", "clear", "copy", "delete", "delete-data", "delete-insert", "delete-where", "drop", "move",
    "syntax-update-1", "syntax-update-2", "update-silent",
)
# These need LOAD, which semantic leaves out. The last two would pass, but only for that reason.
SKIPPED_UPDATES = {
    "syntax-update-1/syntax-update-01.ru", "syntax-update-1/syntax-update-02.ru", "syntax-update-1/syntax-update-03.ru",
    "syntax-update-1/syntax-update-04.ru", "syntax-update-1/syntax-update-37.ru", "update-silent/load-silent.ru",
    "update-silent/load-silent-into.ru", "syntax-update-1/syntax-update-bad-01.ru", "syntax-update-1/syntax-update-bad-09.ru",
}
PROJECT = Path(__file__).resolve().parent.parent


def from_result(result):
    if result.type == "ASK":
        return result.askAnswer
    if result.type == "CONSTRUCT":
        return result.graph
    return [str(name) for name in result.vars], [
        {str(name): value for name, value in row.items() if value is not None}
        for row in result.bindings
    ]


def expected_result(path, url):
    if path.suffix in (".srx", ".srj"):
        with path.open("rb") as source:
            return from_result(Result.parse(source, format="xml" if path.suffix == ".srx" else "json")), False
    if path.suffix == ".tsv":
        return parse_tsv(path.read_text(encoding="utf-8")), False
    graph = rdf.Graph().parse(path, publicID=url)
    result = next(graph.subjects(rdf.RDF.type, RS.ResultSet))
    answer = graph.value(result, RS.boolean)
    if answer is not None:
        if type(answer.value) is not bool:
            raise ValueError(f"invalid ASK result in {path}")
        return answer.value, False
    columns = list(map(str, graph.objects(result, RS.resultVariable)))
    nodes = list(graph.objects(result, RS.solution))
    indices = [graph.value(row, RS["index"]) for row in nodes]
    ordered = any(index is not None for index in indices)
    if ordered:
        if None in indices or len(set(indices)) != len(indices):
            raise ValueError(f"invalid result indices in {path}")
        nodes = [node for _, node in sorted(zip(map(int, indices), nodes))]
    rows = [
        {str(graph.value(binding, RS.variable)): graph.value(binding, RS.value)
         for binding in graph.objects(row, RS.binding)}
        for row in nodes
    ]
    return (columns, rows), ordered


def tsv_term(value):
    for datatype, pattern in (
        (rdf.XSD.integer, r"[+-]?[0-9]+"),
        (rdf.XSD.decimal, r"[+-]?[0-9]*\.[0-9]+"),
        (rdf.XSD.double, r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)[eE][+-]?[0-9]+"),
    ):
        if re.fullmatch(pattern, value):
            return rdf.Literal(value, datatype=datatype, normalize=False)
    return from_n3(value)


def parse_tsv(text):
    if not text.endswith("\n"):
        raise ValueError("TSV must end with a newline")
    header, *rows = text[:-1].split("\n")
    columns = [name[1:] for name in header.split("\t")] if header else []
    solutions = []
    for row in rows:
        values = row.split("\t") if columns else []
        if len(values) != len(columns) or (not columns and row):
            raise ValueError(f"invalid TSV row: {row!r}")
        solutions.append({name: tsv_term(value) for name, value in zip(columns, values) if value})
    return columns, solutions


def parse_csv(source):
    columns, *rows = csv.reader(source, strict=True)
    solutions = []
    for row in rows:
        if len(row) != len(columns):
            raise ValueError(f"invalid CSV row: {row!r}")
        solutions.append({
            name: rdf.BNode(value[2:]) if value.startswith("_:") else rdf.Literal(value)
            for name, value in zip(columns, row) if value
        })
    return columns, solutions


def csv_peer(result):
    columns, rows = result
    return columns, [
        {name: value if isinstance(value, rdf.BNode) else rdf.Literal(str(value))
         for name, value in row.items() if str(value) or isinstance(value, rdf.BNode)}
        for row in rows
    ]


def numeric_lexical(lexical, datatype):
    if datatype == rdf.XSD.integer:
        return str(int(lexical))
    if datatype == rdf.XSD.decimal:
        value = Decimal(lexical)
        if not value:
            return "0"
        fixed = format(value, "f")
        return fixed.rstrip("0").rstrip(".") if "." in fixed else fixed
    if datatype in (rdf.XSD.float, rdf.XSD.double):
        value = float(lexical)
        if datatype == rdf.XSD.float:
            value = c_float(value).value
        return repr(value if value else 0.0)
    return lexical


def result_graph(result, ordered=False, numeric_values=(), lax=False):
    # A separate node per row keeps multiplicity. Isomorphism allows a single
    # consistent blank-node renaming across all bindings without sorting rows.
    columns, rows = result
    graph = rdf.Graph()
    root = rdf.URIRef("urn:result:root")
    for name in columns:
        graph.add((root, rdf.URIRef("urn:result:column"), rdf.Literal(name)))
    seen = set()
    position = 0
    for row in rows:
        bindings = []
        for name, value in row.items():
            if isinstance(value, rdf.Literal):
                tag = value.language.lower() if value.language else None
                datatype = None if value.datatype == rdf.XSD.string else value.datatype
                lexical = str(value)
                if name in numeric_values:
                    # Computed numerics can use different lexical forms for the same value.
                    lexical = numeric_lexical(lexical, datatype)
                value = rdf.Literal(lexical, lang=tag, datatype=datatype, normalize=False)
            bindings.append((name, value))
        if lax:
            # Compare distinct bindings after normalizing RDF 1.0 plain strings and xsd:string.
            key = frozenset(bindings)
            if key in seen:
                continue
            seen.add(key)
        node = rdf.BNode()
        graph.add((root, rdf.URIRef("urn:result:row"), node))
        if ordered:
            graph.add((node, rdf.URIRef("urn:result:position"), rdf.Literal(position)))
            position += 1
        for name, value in bindings:
            graph.add((node, rdf.URIRef("urn:result:binding:" + quote(name, safe="")), value))
    return graph


def write_dataset(path, dataset):
    def line(triple):
        return " ".join(term.n3() for term in triple) + " .\n"

    with path.open("w", encoding="utf-8") as out:
        out.writelines(line(triple) for triple in dataset.default_graph)
        for graph in dataset.graphs():
            if graph.identifier != dataset.default_graph.identifier:
                out.write(graph.identifier.n3() + " {\n")
                out.writelines(line(triple) for triple in graph)
                out.write("}\n")


def check_case(
    binary, manifest, case, suite, base, workspace, compare_rdflib, ordered=False, numeric_values=(), graph_result=False,
    result_format=None,
):
    action = manifest.value(case, MF.action)
    types = set(manifest.objects(case, rdf.RDF.type))
    positive_syntax = bool(types & {MF.PositiveSyntaxTest, MF.PositiveSyntaxTest11})
    negative_syntax = bool(types & {MF.NegativeSyntaxTest, MF.NegativeSyntaxTest11})
    syntax = positive_syntax or negative_syntax
    query_url = str(action if syntax else manifest.value(action, QT.query))
    source = (suite / query_url.removeprefix(base)).read_text(encoding="utf-8")
    query = f"BASE <{query_url}>\n{source}"
    dataset = rdf.Dataset(default_union=False)
    for url in manifest.objects(action, QT.data):
        dataset.default_graph.parse(suite / str(url).removeprefix(base), publicID=str(url))
    for url in manifest.objects(action, QT.graphData):
        dataset.graph(url).parse(suite / str(url).removeprefix(base), publicID=str(url))
    query_path, data_path = workspace / "query.rq", workspace / "data.trig"
    query_path.write_text(query, encoding="utf-8")
    write_dataset(data_path, dataset)
    flags = ("--format", result_format) if result_format else ()
    result = command(binary, "query", *flags, data_path, query_path)
    if negative_syntax:
        if result.returncode == 1 and not result.stdout and result.stderr:
            return "passed", None
        return "failed", f"expected a query diagnostic with no results, got exit {result.returncode}"
    if result.returncode:
        return "failed", result.stderr.strip() or f"exit {result.returncode}"
    if positive_syntax:
        return "passed", None
    result_url = str(manifest.value(case, MF.result))
    result_path = suite / result_url.removeprefix(base)
    graph_result = graph_result or manifest.value(case, QT.queryForm) == QT.QueryConstruct
    if graph_result:
        expected = rdf.Graph().parse(result_path, publicID=result_url)
        indexed = False
    elif result_format == "csv":
        with result_path.open(encoding="utf-8", newline="") as source:
            expected = parse_csv(source)
        indexed = False
    else:
        expected, indexed = expected_result(result_path, result_url)
    ordered = ordered or indexed
    lax = manifest.value(case, MF.resultCardinality) == MF.LaxCardinality
    if graph_result:
        actual = rdf.Graph().parse(data=result.stdout, format="turtle")
        if not isomorphic(actual, expected):
            return "failed", "CONSTRUCT graph did not match the W3C expected graph"
    elif isinstance(expected, bool):
        if result_format == "json":
            actual = json.loads(result.stdout)
            if actual != {"head": {}, "boolean": expected} or type(actual["boolean"]) is not bool:
                return "failed", "ASK JSON did not match the W3C expected boolean"
        elif result_format == "xml":
            if from_result(Result.parse(BytesIO(result.stdout.encode("utf-8")), format="xml")) is not expected:
                return "failed", "ASK XML did not match the W3C expected boolean"
        elif result.stdout != ("true\n" if expected else "false\n"):
            return "failed", "ASK did not match the W3C expected boolean"
        actual = expected
    else:
        if result_format == "csv":
            bindings = parse_csv(StringIO(result.stdout, newline=""))
        elif result_format == "json":
            bindings = from_result(Result.parse(StringIO(result.stdout), format="json"))
        elif result_format == "xml":
            bindings = from_result(Result.parse(BytesIO(result.stdout.encode("utf-8")), format="xml"))
        else:
            bindings = parse_tsv(result.stdout)
        if isinstance(bindings, bool):
            return "failed", "expected SELECT bindings, received an ASK result"
        if result_format and bindings[0] != expected[0]:
            return "failed", f"{result_format.upper()} column names or order differed from the W3C result"
        actual = result_graph(bindings, ordered, numeric_values, lax)
        if not isomorphic(actual, result_graph(expected, ordered, numeric_values, lax)):
            return "failed", f"{(result_format or 'tsv').upper()} did not match W3C expected bindings"
    if not compare_rdflib:
        return "passed", None
    # RDFLib raises plain Exception for some unsupported paths.
    try:
        peer = from_result(dataset.query(query))
    except Exception as error:
        return "peer difference", f"RDFLib could not evaluate the query: {error}"
    if graph_result:
        if not isinstance(peer, rdf.Graph) or not isomorphic(actual, peer):
            return "peer difference", "RDFLib differed from the W3C CONSTRUCT graph"
    elif isinstance(actual, bool):
        if peer != actual:
            return "peer difference", "RDFLib differed from the W3C ASK result"
    elif isinstance(peer, bool) or any(not isinstance(value, (rdf.URIRef, rdf.BNode, rdf.Literal))
                                      for row in peer[1] for value in row.values()):
        return "peer difference", "RDFLib did not return RDF bindings"
    elif not isomorphic(actual, result_graph(csv_peer(peer) if result_format == "csv" else peer,
                                            ordered, numeric_values, lax)):
        return "peer difference", "RDFLib differed from the W3C result"
    return "passed", None


def update_dataset(manifest, node, suite, base):
    dataset = rdf.Dataset(default_union=False)
    for url in manifest.objects(node, UT.data):
        dataset.default_graph.parse(suite / str(url).removeprefix(base), publicID=str(url))
    for entry in manifest.objects(node, UT.graphData):
        url = str(manifest.value(entry, UT.graph))
        name = rdf.URIRef(str(manifest.value(entry, rdf.RDFS.label)))
        dataset.graph(name).parse(suite / url.removeprefix(base), publicID=url)
    return dataset


def graphs_by_name(dataset):
    # The tests do not say whether an emptied graph still exists.
    return {str(graph.identifier): graph for graph in dataset.graphs() if len(graph)}


def check_update(binary, manifest, case, suite, base, workspace):
    action = manifest.value(case, MF.action)
    types = set(manifest.objects(case, rdf.RDF.type))
    negative = bool(types & {MF.NegativeUpdateSyntaxTest11, MF.NegativeSyntaxTest11})
    syntax = negative or MF.PositiveUpdateSyntaxTest11 in types
    if not syntax and MF.UpdateEvaluationTest not in types and UT.UpdateEvaluationTest not in types:
        raise ValueError(f"unknown update test type for {case}")
    url = str(action if syntax else manifest.value(action, UT.request))
    request = (suite / url.removeprefix(base)).read_text(encoding="utf-8")
    update_path, data_path = workspace / "update.ru", workspace / "data.trig"
    update_path.write_text(f"BASE <{url}>\n{request}", encoding="utf-8")
    write_dataset(data_path, rdf.Dataset() if syntax else update_dataset(manifest, action, suite, base))
    result = command(binary, "update", data_path, update_path)
    if negative:
        if result.returncode == 1 and not result.stdout and result.stderr:
            return "passed", None
        return "failed", f"expected an update diagnostic with no output, got exit {result.returncode}"
    # Some syntax tests name graphs that no data supplies. Running those fails, but only after parsing.
    if syntax and result.returncode == 1 and "does not exist" in result.stderr:
        return "passed", None
    if result.returncode:
        return "failed", result.stderr.strip() or f"exit {result.returncode}"
    if syntax:
        return "passed", None
    actual = rdf.Dataset(default_union=False)
    actual.parse(data=result.stdout, format="trig")
    actual = graphs_by_name(actual)
    expected = graphs_by_name(update_dataset(manifest, manifest.value(case, MF.result), suite, base))
    if actual.keys() != expected.keys():
        return "failed", f"graphs {sorted(actual)} did not match {sorted(expected)}"
    for name, graph in expected.items():
        if not isomorphic(actual[name], graph):
            return "failed", f"graph {name} did not match the W3C result"
    return "passed", None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=PROJECT / "semantic", help="built semantic executable")
    parser.add_argument("--suite", type=Path, help=f"local W3C checkout at {SUITE_REVISION}; otherwise fetch it")
    parser.add_argument("--compare-rdflib", action="store_true", help="also compare RDFLib's query results")
    args = parser.parse_args()
    binary = args.binary.resolve()
    if not binary.is_file():
        parser.error(f"{binary} does not exist; run blood build or pass --binary")
    rdf.NORMALIZE_LITERALS = False
    # Some fixtures contain invalid literals on purpose; RDFLib logs a traceback for each one.
    logging.getLogger("rdflib.term").setLevel(logging.ERROR)
    rdf_sparql.SPARQL_LOAD_GRAPHS = False
    selected = json.loads(Path(__file__).with_name("sparql_cases.json").read_text(encoding="utf-8"))
    counts, updates = Counter(), Counter()
    try:
        with TemporaryDirectory(prefix="semantic-sparql-") as directory:
            workspace = Path(directory)
            root = checkout(args.suite, workspace, SUITE_URL, SUITE_REVISION, "sparql")
            for folder, ids in selected.items():
                relative = folder if "/" in folder else f"sparql10/{folder}"
                suite, base = root / relative, BASE + relative + "/"
                manifest = rdf.Graph().parse(suite / "manifest.ttl", publicID=base + "manifest.ttl")
                cases = {str(case).rsplit("#", 1)[-1]: case for case in manifest.subjects(MF.action)}
                for fixture in ids:
                    options = fixture if isinstance(fixture, dict) else {"id": fixture}
                    case_id = options["id"]
                    if case_id not in cases:
                        raise ValueError(f"no case {case_id} in {folder}")
                    status, detail = check_case(
                        binary, manifest, cases[case_id], suite, base, workspace, args.compare_rdflib,
                        ordered=options.get("ordered", False), numeric_values=options.get("numeric_values", ()),
                         graph_result=options.get("graph_result", False), result_format=options.get("format"),
                    )
                    counts[status] += 1
                    if detail:
                        print(f"{status}: {folder}/{case_id}: {detail}")
            skipped = 0
            for folder in UPDATE_FOLDERS:
                suite, base = root / "sparql11" / folder, f"{BASE}sparql11/{folder}/"
                manifest = rdf.Graph().parse(suite / "manifest.ttl", publicID=base + "manifest.ttl")
                for case in sorted(manifest.subjects(MF.action)):
                    action = manifest.value(case, MF.action)
                    request = str(manifest.value(action, UT.request) or action).removeprefix(f"{BASE}sparql11/")
                    if request in SKIPPED_UPDATES:
                        skipped += 1
                        continue
                    status, detail = check_update(binary, manifest, case, suite, base, workspace)
                    updates[status] += 1
                    if detail:
                        print(f"{status}: {request}: {detail}")
            if skipped != len(SKIPPED_UPDATES):
                raise ValueError(f"skipped {skipped} update tests instead of {len(SKIPPED_UPDATES)}")
    except (OSError, ValueError, csv.Error, subprocess.SubprocessError) as error:
        parser.exit(1, f"SPARQL conformance: {error}\n")
    print(f"W3C SPARQL {SUITE_REVISION[:12]}: {counts['passed'] + counts['peer difference']} passed, "
          f"{counts['failed']} regressions, {counts['peer difference']} RDFLib differences")
    print(f"W3C SPARQL Update: {updates['passed']} passed, {updates['failed']} regressions, {skipped} skipped because they need LOAD")
    return int(counts["failed"] + updates["failed"] != 0)


if __name__ == "__main__":
    raise SystemExit(main())
