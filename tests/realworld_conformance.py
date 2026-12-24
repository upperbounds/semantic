#!/usr/bin/env python3
"""Check pinned public datasets that are published in several RDF serializations.

Each dataset lists files that should hold the same RDF. Every file is parsed with
`semantic convert --to nquads`, and each result is compared with the first file's
using `semantic compare`, so the publisher's other serializations act as the
expected output. Selected files also run SPARQL queries against pinned results.
Downloads are verified against their SHA-256 and cached.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import time
import urllib.request

from conformance_support import command

MANIFEST = Path(__file__).with_name("realworld_datasets.json")
PROJECT = MANIFEST.parent.parent
USER_AGENT = "semantic-conformance/0.1 (RDF parser test harness)"
BASE_FORMATS = (".ttl", ".trig", ".jsonld", ".n3")
DOUBLE = re.compile(r'"([^"\\]*)"\^\^<http://www\.w3\.org/2001/XMLSchema#double>')


def default_cache():
    root = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(root) / "semantic" / "realworld"


def load_manifest():
    datasets = json.loads(MANIFEST.read_text(encoding="utf-8"))["datasets"]
    seen = set()
    for dataset in datasets:
        if dataset["id"] in seen:
            raise ValueError(f"duplicate dataset {dataset['id']}")
        seen.add(dataset["id"])
        names = [entry["name"] for entry in dataset["files"]]
        if len(set(names)) != len(names):
            raise ValueError(f"{dataset['id']}: duplicate file names")
        if set(dataset.get("known_mismatch", {})) - set(names[1:]):
            raise ValueError(f"{dataset['id']}: known_mismatch names a reference or unknown file")
        queries = set()
        for case in dataset.get("sparql", []):
            label = f"{dataset['id']}/{case['id']}"
            if case["id"] in queries:
                raise ValueError(f"{label}: duplicate SPARQL check")
            queries.add(case["id"])
            inputs = case["inputs"]
            if not inputs or set(inputs) - set(names) or len(inputs) != len(set(inputs)):
                raise ValueError(f"{label}: SPARQL inputs must name distinct pinned files")
    return datasets


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(dataset, entry, cache, offline):
    """Return the cached path of a file, downloading it when it is missing."""
    path = cache / dataset["id"] / entry["name"]
    if path.is_file():
        actual = sha256(path)
        if actual == entry["sha256"]:
            return path
        if offline:
            raise ValueError(f"{path} has SHA-256 {actual}; expected {entry['sha256']}")
    elif offline:
        raise ValueError(f"{path} is not cached; run without --offline first")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    request = urllib.request.Request(entry["url"], headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response, partial.open("wb") as stream:
        while block := response.read(1 << 20):
            stream.write(block)
    actual = sha256(partial)
    if actual != entry["sha256"]:
        partial.unlink()
        raise ValueError(
            f"{entry['url']} has SHA-256 {actual}; expected {entry['sha256']}. "
            "The upstream file changed: review it and update the pin."
        )
    partial.replace(path)
    return path


def normalize(text, graph, digits):
    """Lift a single named graph into the default graph and round xsd:double values."""
    lines = text.splitlines()
    if graph is not None:
        suffix = f" <{graph}> ."
        stray = sum(not line.endswith(suffix) for line in lines)
        if stray:
            raise ValueError(f"{stray} quad(s) outside the declared graph <{graph}>")
        lines = [line[: -len(suffix)] + " ." for line in lines]
    if digits is not None:
        def rounded(match):
            value = float(match.group(1))
            return f'"{value:.{digits}g}"^^<http://www.w3.org/2001/XMLSchema#double>'
        lines = [DOUBLE.sub(rounded, line) for line in lines]
    return "".join(line + "\n" for line in lines)


def parse(binary, dataset, entry, source, workspace):
    args = ["convert", "--to", "nquads"]
    if source.suffix in BASE_FORMATS:
        args += ["--base", entry["url"]]
    started = time.monotonic()
    result = command(binary, *args, source)
    elapsed = time.monotonic() - started
    if result.returncode != 0:
        raise ValueError(f"conversion exited {result.returncode}: {result.stderr.strip()}")
    output = workspace / dataset["id"] / f"{entry['name']}.nq"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(normalize(result.stdout, entry.get("graph"), dataset.get("double_digits")), encoding="utf-8")
    return output, result.stdout.count("\n"), elapsed


def check_query(binary, source, query, expected):
    result = command(binary, "query", "--format", "json", source, query)
    if result.returncode != 0:
        raise ValueError(f"query exited {result.returncode}: {result.stderr.strip()}")
    actual = json.loads(result.stdout)
    if actual != expected:
        raise ValueError(f"SPARQL JSON differed from the pinned result: {json.dumps(actual)[:600]}")


def check_dataset(dataset, binary, cache, workspace, offline):
    """Return report lines, regression count, and passing query count."""
    known = dataset.get("known_mismatch", {})
    report, failures, reference, reference_name = [], 0, None, None
    passed_queries = 0
    queries = []
    for i, case in enumerate(dataset.get("sparql", [])):
        query = workspace / dataset["id"] / f"query-{i}.rq"
        query.parent.mkdir(parents=True, exist_ok=True)
        query.write_text(case["query"], encoding="utf-8")
        queries.append((query, case))
    for entry in dataset["files"]:
        label = f"{dataset['id']}/{entry['name']}"
        try:
            source = fetch(dataset, entry, cache, offline)
            output, quads, elapsed = parse(binary, dataset, entry, source, workspace)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            report.append(f"failed: {label}: {error}")
            failures += 1
            continue
        for query, case in queries:
            if entry["name"] not in case["inputs"]:
                continue
            query_label = f"{label}/{case['id']}"
            try:
                check_query(binary, source, query, case["expected"])
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                report.append(f"failed: {query_label}: {error}")
                failures += 1
            else:
                report.append(f"query matched: {query_label}")
                passed_queries += 1
        status = f"{quads} quads in {elapsed:.2f}s"
        if reference is None:
            reference, reference_name = output, entry["name"]
            report.append(f"parsed: {label}: {status} (reference)")
            continue
        check = command(binary, "compare", reference, output)
        equal = check.returncode == 0 and check.stdout == "equal\n"
        different = check.returncode == 1 and check.stdout == "different\n"
        if entry["name"] in known:
            if different:
                report.append(f"known mismatch: {label}: {known[entry['name']]}")
            else:
                report.append(f"failed: {label}: known mismatch changed; review its manifest entry (exit {check.returncode})")
                failures += 1
        elif equal:
            report.append(f"equal: {label}: {status}")
        else:
            detail = " ".join((check.stdout + check.stderr).split())
            report.append(f"failed: {label}: differs from {reference_name} ({detail})")
            failures += 1
    return report, failures, passed_queries


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--binary", type=Path, default=PROJECT / "semantic", help="built semantic executable")
    parser.add_argument("--cache", type=Path, default=default_cache(), help="download cache (default: %(default)s)")
    parser.add_argument("--offline", action="store_true", help="use only cached downloads")
    parser.add_argument("--only", action="append", metavar="ID", help="run only this dataset (repeatable)")
    parser.add_argument("--jobs", type=int, default=4, help="parallel datasets (default: 4)")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    binary = args.binary.resolve()
    if not binary.is_file():
        parser.error(f"{binary} does not exist; run blood build or pass --binary")
    try:
        datasets = load_manifest()
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"real-world datasets: {error}\n")
    if args.only:
        unknown = set(args.only) - {dataset["id"] for dataset in datasets}
        if unknown:
            parser.error(f"unknown dataset(s): {', '.join(sorted(unknown))}")
        datasets = [dataset for dataset in datasets if dataset["id"] in args.only]
    with TemporaryDirectory(prefix="semantic-realworld-") as temp:
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            results = list(pool.map(
                lambda dataset: check_dataset(dataset, binary, args.cache, Path(temp), args.offline),
                datasets,
            ))
    failures = passed_queries = 0
    for report, count, passed in results:
        print("\n".join(report))
        failures += count
        passed_queries += passed
    files = sum(len(dataset["files"]) for dataset in datasets)
    queries = sum(len(case["inputs"]) for dataset in datasets for case in dataset.get("sparql", []))
    print(f"Real-world datasets: {len(datasets)} datasets, {files} files; "
          f"{passed_queries}/{queries} SPARQL checks passed; {failures} regressions")
    return int(failures != 0)


if __name__ == "__main__":
    raise SystemExit(main())
