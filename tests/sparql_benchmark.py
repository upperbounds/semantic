#!/usr/bin/env python3
"""Measure and verify local SPARQL workloads on deterministic synthetic RDF."""

import argparse
import json
import os
from pathlib import Path
import platform
import shlex
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory


PROJECT = Path(__file__).resolve().parent.parent
PREFIX = "PREFIX b: <urn:bench:>\n"
DEFAULT_WORKLOADS = ("selective-join", "property-path", "grouped-sort", "parse-only", "subject-lookup", "rdfs-query")
PATH_STARTS = 16
GROUP_LIMIT = 10
PATH_LIMIT = 10
MANY_STARTS = PREFIX + f"""\
SELECT ?start ?item WHERE {{
  VALUES ?start {{ {" ".join(f"b:item{i}" for i in range(PATH_STARTS))} }}
  ?start b:next+ ?item .
}}
"""
GROUPED_SORT = PREFIX + """\
SELECT ?group (SUM(?value) AS ?total) WHERE {
  ?group b:sample ?value .
}
GROUP BY ?group
ORDER BY DESC(?total) ?group
"""
# The dataset has no rdf:type or b:marked triples, so every rdfs-query row depends on inference.
SCHEMA = """\
@prefix b: <urn:bench:> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
b:group rdfs:domain b:Member .
b:Member rdfs:subClassOf b:Resource .
b:selected rdfs:subPropertyOf b:marked .
"""
QUERIES = {
    "selective-join": PREFIX + """\
SELECT ?item ?group ?value WHERE {
  ?item b:selected true ;
        b:group ?group ;
        b:value ?value .
}
""",
    "property-path": PREFIX + """\
SELECT ?item WHERE { b:item0 b:next+ ?item }
""",
    "property-path-many-starts": MANY_STARTS,
    "property-path-many-starts-limit": MANY_STARTS + f"LIMIT {PATH_LIMIT}\n",
    "grouped-sort": GROUPED_SORT,
    "grouped-sort-limit": GROUPED_SORT + f"LIMIT {GROUP_LIMIT}\n",
    "subject-lookup": PREFIX + """\
SELECT ?property ?value WHERE { b:item0 ?property ?value }
""",
    "rdfs-query": PREFIX + """\
SELECT ?item WHERE { ?item a b:Resource ; b:marked true }
""",
    "ask": PREFIX + """\
ASK { ?item b:group ?group ; b:value ?value }
""",
}
HEADERS = {
    "selective-join": "?item\t?group\t?value",
    "property-path": "?item",
    "property-path-many-starts": "?start\t?item",
    "property-path-many-starts-limit": "?start\t?item",
    "grouped-sort": "?group\t?total",
    "grouped-sort-limit": "?group\t?total",
    "subject-lookup": "?property\t?value",
    "rdfs-query": "?item",
    "ask": "true",
}


def group_count(size):
    return (size + 7) // 8


def item_value(i):
    # Permute each block so totals are not preordered and every member value is unique.
    return (i // 65536) * 65536 + (i * 25173 + 13849) % 65536


def write_dataset(path, size):
    groups = group_count(size)
    triples = 0
    with path.open("w", encoding="ascii", newline="\n") as out:
        out.write("@prefix b: <urn:bench:> .\n")
        for i in range(size):
            group, value = i % groups, item_value(i)
            out.write(f"b:item{i} b:group {group} ; b:value {value} .\n")
            out.write(f"b:bucket{group} b:sample {value} .\n")
            triples += 3
            if i % 16 == 0:
                out.write(f"b:item{i} b:selected true .\n")
                triples += 1
            if i + 1 < size:
                out.write(f"b:item{i} b:next b:item{i + 1} .\n")
                triples += 1
            if i % 4 == 0 and i + 2 < size:
                out.write(f"b:item{i} b:next b:item{i + 2} .\n")
                triples += 1
    return triples


def expected_rows(workload, size):
    groups = group_count(size)
    if workload in ("parse-only", "ask"):
        return []
    if workload == "subject-lookup":
        rows = {
            "<urn:bench:group>\t0",
            f"<urn:bench:value>\t{item_value(0)}",
            '<urn:bench:selected>\t"true"^^<http://www.w3.org/2001/XMLSchema#boolean>',
        }
        return rows | {f"<urn:bench:next>\t<urn:bench:item{i}>" for i in (1, 2) if i < size}
    if workload == "rdfs-query":
        return {f"<urn:bench:item{i}>" for i in range(0, size, 16)}
    if workload == "selective-join":
        return {f"<urn:bench:item{i}>\t{i % groups}\t{item_value(i)}" for i in range(0, size, 16)}
    if workload == "property-path":
        return {f"<urn:bench:item{i}>" for i in range(1, size)}
    if workload in ("property-path-many-starts", "property-path-many-starts-limit"):
        return {
            f"<urn:bench:item{start}>\t<urn:bench:item{end}>"
            for start in range(min(PATH_STARTS, size))
            for end in range(start + 1, size)
        }
    totals = [0] * groups
    for i in range(size):
        totals[i % groups] += item_value(i)
    order = sorted(range(groups), key=lambda g: (-totals[g], f"urn:bench:bucket{g}"))
    if workload == "grouped-sort-limit":
        order = order[:GROUP_LIMIT]
    return [f"<urn:bench:bucket{g}>\t{totals[g]}" for g in order]


def command(workload, data, workspace):
    if workload == "parse-only":
        return ["validate", data]
    inference = ["--rdfs", "--schema", workspace / "schema.ttl"] if workload == "rdfs-query" else []
    return ["query", data, workspace / f"{workload}.rq", *inference]


def measure(timer, binary, workload, data, workspace):
    output = workspace / "stdout"
    measured = subprocess.run(
        [timer, output, binary, *command(workload, data, workspace)],
        capture_output=True, encoding="utf-8", errors="replace",
    )
    if measured.returncode != 0:
        raise ValueError(f"{workload} exited with status {measured.returncode}: {measured.stderr.strip()}")
    elapsed, peak_bytes = map(int, measured.stdout.split())
    return {"elapsed_seconds": elapsed / 1e9, "peak_rss_bytes": peak_bytes}, output


def row_count(workload, expected):
    # Without ORDER BY, any PATH_LIMIT of the expected rows are a correct answer.
    return min(PATH_LIMIT, len(expected)) if workload == "property-path-many-starts-limit" else len(expected)


def verify(output, workload, first_line, expected):
    with output.open(encoding="utf-8") as source:
        header = source.readline().removesuffix("\n")
        rows = [line.removesuffix("\n") for line in source]
    if header != first_line:
        raise ValueError(f"{workload}: unexpected first line {header!r}, expected {first_line!r}")
    count = row_count(workload, expected)
    if isinstance(expected, set):
        correct = len(set(rows)) == count and expected.issuperset(rows)
    else:
        correct = rows == expected
    if len(rows) != count or not correct:
        raise ValueError(f"{workload}: unexpected output ({len(rows)} rows, expected {count})")


def integer_at_least(minimum):
    def parse(text):
        try:
            value = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError("expected an integer") from None
        if value < minimum:
            raise argparse.ArgumentTypeError(f"must be at least {minimum}")
        return value
    return parse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=PROJECT / "semantic", help="built semantic executable")
    parser.add_argument("--server-binary", type=Path, help="built semantic-serve executable; only its size is reported")
    parser.add_argument("--sizes", type=integer_at_least(1), nargs="+", default=[1000, 4000, 10000],
                        help="dataset sizes in resource count (default: 1000 4000 10000)")
    parser.add_argument("--workload", choices=[*QUERIES, "parse-only"], action="append",
                        help="workload to run; repeat to compare, or omit for the default workloads")
    parser.add_argument("--warmups", type=integer_at_least(0), default=1)
    parser.add_argument("--repeats", type=integer_at_least(1), default=3)
    parser.add_argument("--json", action="store_true", help="emit metadata and individual samples as JSON")
    args = parser.parse_args()
    if sys.platform not in {"linux", "darwin"}:
        parser.error("per-process peak RSS measurement requires Linux or macOS")
    binary = args.binary.resolve()
    server = args.server_binary.resolve() if args.server_binary else None
    for path, option in ((binary, "--binary"), (server, "--server-binary")):
        if path and (not path.is_file() or not os.access(path, os.X_OK)):
            parser.error(f"{path} is not an executable; run blood build or pass {option}")
    binary_bytes = binary.stat().st_size
    server_bytes = server.stat().st_size if server else None
    workloads = list(dict.fromkeys(args.workload or DEFAULT_WORKLOADS))

    results = []
    try:
        with TemporaryDirectory(prefix="semantic-benchmark-") as directory:
            workspace = Path(directory)
            timer = workspace / "measure"
            compiler = shlex.split(os.environ.get("CC", "cc"))
            subprocess.run(
                [*compiler, "-O2", "-std=c11", "-Wall", "-Wextra",
                 Path(__file__).with_name("sparql_benchmark_time.c"), "-o", timer],
                check=True,
            )
            data = workspace / "data.ttl"
            (workspace / "schema.ttl").write_text(SCHEMA, encoding="ascii")
            for name, query in QUERIES.items():
                (workspace / f"{name}.rq").write_text(query, encoding="ascii")
            for size in args.sizes:
                triples = write_dataset(data, size)
                for workload in workloads:
                    first_line = HEADERS.get(workload, f"{data}: valid turtle, {triples} triples")
                    expected = expected_rows(workload, size)
                    samples = []
                    for i in range(args.warmups + args.repeats):
                        sample, output = measure(timer, binary, workload, data, workspace)
                        verify(output, workload, first_line, expected)
                        if i >= args.warmups:
                            samples.append(sample)
                    results.append({
                        "resources": size,
                        "triples": triples,
                        "workload": workload,
                        "rows": row_count(workload, expected),
                        "median_seconds": statistics.median(s["elapsed_seconds"] for s in samples),
                        "max_peak_rss_bytes": max(s["peak_rss_bytes"] for s in samples),
                        "samples": samples,
                    })
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"SPARQL benchmark: {error}\n")

    if args.json:
        print(json.dumps({
            "binary": str(binary),
            "binary_bytes": binary_bytes,
            **({"server_binary": str(server), "server_binary_bytes": server_bytes} if server else {}),
            "platform": platform.platform(),
            "warmups": args.warmups,
            "repeats": args.repeats,
            "results": results,
        }, indent=2))
    else:
        print(f"{args.repeats} measured runs per workload after {args.warmups} warmups")
        width = max(16, max(map(len, workloads)))
        print(f"{'resources':>10} {'triples':>10} {'workload':<{width}} {'rows':>10} {'median ms':>10} {'peak MiB':>10}")
        for result in results:
            print(f"{result['resources']:>10} {result['triples']:>10} {result['workload']:<{width}} "
                  f"{result['rows']:>10} {result['median_seconds'] * 1000:>10.2f} "
                  f"{result['max_peak_rss_bytes'] / 2**20:>10.2f}")
        print(f"semantic executable: {binary_bytes:,} bytes")
        if server:
            print(f"semantic-serve executable: {server_bytes:,} bytes")


if __name__ == "__main__":
    main()
