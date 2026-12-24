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
DEFAULT_WORKLOADS = ("selective-join", "property-path", "grouped-sort")
PATH_STARTS = 16
GROUP_LIMIT = 10
GROUPED_SORT = PREFIX + """\
SELECT ?group (SUM(?value) AS ?total) WHERE {
  ?group b:sample ?value .
}
GROUP BY ?group
ORDER BY DESC(?total) ?group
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
    "property-path-many-starts": PREFIX + f"""\
SELECT ?start ?item WHERE {{
  VALUES ?start {{ {" ".join(f"b:item{i}" for i in range(PATH_STARTS))} }}
  ?start b:next+ ?item .
}}
""",
    "grouped-sort": GROUPED_SORT,
    "grouped-sort-limit": GROUPED_SORT + f"LIMIT {GROUP_LIMIT}\n",
}
HEADERS = {
    "selective-join": "?item\t?group\t?value",
    "property-path": "?item",
    "property-path-many-starts": "?start\t?item",
    "grouped-sort": "?group\t?total",
    "grouped-sort-limit": "?group\t?total",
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
    if workload == "selective-join":
        return {f"<urn:bench:item{i}>\t{i % groups}\t{item_value(i)}" for i in range(0, size, 16)}
    if workload == "property-path":
        return {f"<urn:bench:item{i}>" for i in range(1, size)}
    if workload == "property-path-many-starts":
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


def measure(timer, binary, data, query, workspace):
    output = workspace / "stdout"
    measured = subprocess.run(
        [timer, output, binary, "query", data, query], capture_output=True, encoding="utf-8", errors="replace",
    )
    if measured.returncode != 0:
        raise ValueError(f"{query.stem} exited with status {measured.returncode}: {measured.stderr.strip()}")
    elapsed, peak_bytes = map(int, measured.stdout.split())
    return {"elapsed_seconds": elapsed / 1e9, "peak_rss_bytes": peak_bytes}, output


def verify(output, workload, expected):
    with output.open(encoding="utf-8") as source:
        header = source.readline().removesuffix("\n")
        rows = [line.removesuffix("\n") for line in source]
    values = set(rows) if isinstance(expected, set) else rows
    if header != HEADERS[workload] or len(rows) != len(expected) or values != expected:
        raise ValueError(f"{workload}: unexpected TSV output ({len(rows)} rows, expected {len(expected)})")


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
    parser.add_argument("--sizes", type=integer_at_least(1), nargs="+", default=[1000, 4000, 10000],
                        help="dataset sizes in resource count (default: 1000 4000 10000)")
    parser.add_argument("--workload", choices=QUERIES, action="append",
                        help="workload to run; repeat to compare, or omit for the three original workloads")
    parser.add_argument("--warmups", type=integer_at_least(0), default=1)
    parser.add_argument("--repeats", type=integer_at_least(1), default=3)
    parser.add_argument("--json", action="store_true", help="emit metadata and individual samples as JSON")
    args = parser.parse_args()
    if sys.platform not in {"linux", "darwin"}:
        parser.error("per-process peak RSS measurement requires Linux or macOS")
    binary = args.binary.resolve()
    if not binary.is_file() or not os.access(binary, os.X_OK):
        parser.error(f"{binary} is not an executable; run blood build or pass --binary")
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
            for workload in workloads:
                (workspace / f"{workload}.rq").write_text(QUERIES[workload], encoding="ascii")
            for size in args.sizes:
                triples = write_dataset(data, size)
                for workload in workloads:
                    query = workspace / f"{workload}.rq"
                    expected = expected_rows(workload, size)
                    samples = []
                    for i in range(args.warmups + args.repeats):
                        sample, output = measure(timer, binary, data, query, workspace)
                        verify(output, workload, expected)
                        if i >= args.warmups:
                            samples.append(sample)
                    results.append({
                        "resources": size,
                        "triples": triples,
                        "workload": workload,
                        "rows": len(expected),
                        "median_seconds": statistics.median(s["elapsed_seconds"] for s in samples),
                        "max_peak_rss_bytes": max(s["peak_rss_bytes"] for s in samples),
                        "samples": samples,
                    })
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"SPARQL benchmark: {error}\n")

    if args.json:
        print(json.dumps({
            "binary": str(binary),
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


if __name__ == "__main__":
    main()
