#!/usr/bin/env python3
"""Time semantic, Oxigraph, and Apache Jena on the same data and queries, checking that their answers agree."""

import argparse
import http.client
import json
from pathlib import Path
import re
import shutil
import socket
import statistics
import subprocess
from tempfile import TemporaryDirectory
import time
import urllib.parse

import sparql_benchmark as benchmark

PROJECT = benchmark.PROJECT
WORKLOADS = ("subject-lookup", "selective-join", "property-path", "grouped-sort")
SCHEMA_PREFIXES = "PREFIX schema: <https://schema.org/>\nPREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
SCHEMAORG_QUERIES = {
    "ancestors": SCHEMA_PREFIXES + "SELECT ?c { schema:Dentist rdfs:subClassOf+ ?c }",
    "properties-by-domain": SCHEMA_PREFIXES
    + "SELECT ?d (COUNT(?p) AS ?n) { ?p schema:domainIncludes ?d } GROUP BY ?d",
    "subclass-labels": SCHEMA_PREFIXES
    + "SELECT ?c ?l { ?c rdfs:subClassOf+ schema:CreativeWork ; rdfs:label ?l }",
}
WARMUP_REQUESTS = 500  # Each request opens a connection, so more could use up the local ports.
FAILED = "failed"


def record(results, **result):
    results.append(result)
    print("  ".join(f"{v:.1f}" if isinstance(v, float) else str(v) for v in result.values()), flush=True)


def tsv_rows(text):
    def value(term):
        literal = re.fullmatch(r'"(.*)"(?:\^\^<.*>)?', term)
        return literal.group(1) if literal else term

    lines = text.splitlines()
    return lines[0], sorted(tuple(map(value, line.split("\t"))) for line in lines[1:])


def json_rows(body):
    answer = json.loads(body)
    names = answer["head"]["vars"]
    return sorted(tuple(row.get(name, {}).get("value", "") for name in names) for row in answer["results"]["bindings"])


def compare_commands(args, workspace, timer, results, data, label, queries):
    """Time one-off commands. Oxigraph can only query a database on disk, so its load time counts too."""
    output = workspace / "output"
    store = workspace / "store"
    jena = [args.java, f"-Dlog4j.configurationFile={args.jena}/log4j2.properties", "-cp", f"{args.jena}/lib/*"]

    def run(command):
        done = subprocess.run([timer, output, *command], capture_output=True, text=True)
        if "StackOverflowError" in done.stderr:
            return None
        if done.returncode != 0:
            raise ValueError(f"{command} failed: {done.stderr[-800:]}")
        elapsed, peak = map(int, done.stdout.split())
        return elapsed / 1e6, peak / 2**20

    tasks = {}
    if label != "schema.org":  # Its blank node labels and escapes differ between writers.
        tasks["convert"] = {
            "semantic": [args.semantic, "convert", data, "--to", "nt"],
            "oxigraph": [args.oxigraph, "convert", "-f", data, "--to-format", "nt"],
            "jena": [*jena, "riotcmd.riot", "--output=nt", data],
        }
    for name, text in queries.items():
        query = workspace / f"{name}.rq"
        query.write_text(text)
        tasks[name] = {
            "semantic": [args.semantic, "query", data, query, "--format", "tsv"],
            "oxigraph": [args.oxigraph, "query", "-l", store, "--query-file", query, "--results-format", "tsv"],
            "jena": [*jena, "arq.arq", "--data", data, "--query", query, "--results=TSV"],
        }

    loads = []
    for _ in range(args.repeats):
        shutil.rmtree(store, ignore_errors=True)
        loads.append(run([args.oxigraph, "load", "-l", store, "-f", data]))
    load = statistics.median(ms for ms, _ in loads)
    load_peak = max(mib for _, mib in loads)
    record(results, data=label, task="load", tool="oxigraph", ms=load, mib=load_peak)

    for task, commands in tasks.items():
        samples = {tool: [] for tool in commands}
        reference = None
        for i in range(args.repeats + 1):  # The first round is a warmup, and checks the answers.
            for tool, command in list(commands.items()):
                sample = run(command)
                if sample is None:
                    record(results, data=label, task=task, tool=tool, ms=FAILED, reason="stack overflow")
                    del commands[tool], samples[tool]
                elif i > 0:
                    samples[tool].append(sample)
                else:
                    text = output.read_text()
                    answer = sorted(text.splitlines()) if task == "convert" else tsv_rows(text)
                    reference = reference or answer
                    if answer != reference:
                        raise ValueError(f"{task}: {tool} gives a different answer from semantic")
        for tool, measured in samples.items():
            ms = statistics.median(ms for ms, _ in measured)
            mib = max(mib for _, mib in measured)
            if tool == "oxigraph" and task != "convert":
                record(results, data=label, task=task, tool=tool, ms=ms + load, mib=max(mib, load_peak), loaded_ms=ms)
            else:
                record(results, data=label, task=task, tool=tool, ms=ms, mib=mib)


def ask_server(port, path, query):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        connection.request("POST", path, urllib.parse.urlencode({"query": query}), {
            "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/sparql-results+json",
        })
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def compare_servers(args, workspace, results, data, label, queries):
    """Time queries to a server that has already loaded the data."""
    reference = {}
    for tool in ("semantic", "oxigraph", "jena"):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        started = time.perf_counter()
        if tool == "semantic":
            path, command = "/sparql", [args.server, data, "--port", str(port)]
        elif tool == "oxigraph":
            store = workspace / "server-store"
            shutil.rmtree(store, ignore_errors=True)
            subprocess.run([args.oxigraph, "load", "-l", store, "-f", data], check=True, capture_output=True)
            path, command = "/query", [args.oxigraph, "serve-read-only", "-l", store, "-b", f"127.0.0.1:{port}"]
        else:
            path, command = "/ds/query", [
                args.java, "-jar", args.fuseki / "fuseki-server.jar", "--localhost", f"--port={port}", f"--file={data}", "/ds",
            ]
        log = workspace / "server.log"
        with log.open("wb") as stream:
            process = subprocess.Popen(command, stdout=stream, stderr=stream, cwd=workspace)
        try:
            while True:
                try:
                    if ask_server(port, path, "ASK { ?s ?p ?o }")[0] == 200:
                        break
                except OSError:
                    pass
                if process.poll() is not None or time.perf_counter() - started > 60:
                    raise ValueError(f"{tool} server did not start: {log.read_text()[-1500:]}")
                time.sleep(0.005)
            record(results, data=label, task="ready", tool=tool, ms=(time.perf_counter() - started) * 1000)
            for name, text in queries.items():
                status, body = ask_server(port, path, text)
                if status != 200:
                    record(results, data=label, task=name, tool=tool, ms=FAILED, reason=f"HTTP {status}")
                    continue
                if json_rows(body) != reference.setdefault(name, json_rows(body)):
                    raise ValueError(f"{name}: {tool} gives a different answer from semantic")
                # Let Java compile its hot code before timing.
                warm = time.perf_counter() + 1.5
                for _ in range(WARMUP_REQUESTS):
                    if time.perf_counter() > warm:
                        break
                    ask_server(port, path, text)
                times = []
                while len(times) < 200 and (len(times) < 5 or sum(times) < 1000):
                    start = time.perf_counter()
                    status, again = ask_server(port, path, text)
                    times.append((time.perf_counter() - start) * 1000)
                    if status != 200 or len(again) != len(body):
                        raise ValueError(f"{name}: {tool} changed its answer while being timed")
                record(results, data=label, task=name, tool=tool, ms=statistics.median(times), requests=len(times))
            memory = subprocess.run(["ps", "-o", "rss=", "-p", str(process.pid)], check=True, capture_output=True, text=True)
            record(results, data=label, task="memory", tool=tool, mib=int(memory.stdout) / 1024)
        finally:
            process.terminate()
            process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("commands", "servers"))
    parser.add_argument("--semantic", type=Path, default=PROJECT / "semantic")
    parser.add_argument("--server", type=Path, default=PROJECT / "semantic-serve")
    parser.add_argument("--oxigraph", type=Path, required=True, help="Oxigraph executable")
    parser.add_argument("--java", type=Path, required=True, help="Java 21 or later executable")
    parser.add_argument("--jena", type=Path, required=True, help="unpacked apache-jena directory")
    parser.add_argument("--fuseki", type=Path, required=True, help="unpacked apache-jena-fuseki directory")
    parser.add_argument("--sizes", type=benchmark.integer_at_least(1), nargs="+", default=[1000, 10000, 100000])
    parser.add_argument("--schemaorg", type=Path, help="Schema.org Turtle file to use instead of generated data")
    parser.add_argument("--repeats", type=benchmark.integer_at_least(1), default=3, help="timed runs of each command")
    parser.add_argument("--json", type=Path, help="also write the results to this file")
    args = parser.parse_args()
    for name in ("semantic", "server", "oxigraph", "java", "jena", "fuseki"):
        path = getattr(args, name).absolute()
        if not path.exists():
            parser.error(f"--{name}: {path} does not exist")
        setattr(args, name, path)

    results = []
    with TemporaryDirectory(prefix="semantic-comparison-") as directory:
        workspace = Path(directory)
        timer = workspace / "timer"
        subprocess.run(["cc", "-O2", PROJECT / "tests/sparql_benchmark_time.c", "-o", timer], check=True)
        if args.schemaorg:
            datasets = [("schema.org", args.schemaorg.absolute(), SCHEMAORG_QUERIES)]
        else:
            datasets = [(size, workspace / "data.ttl", {name: benchmark.QUERIES[name] for name in WORKLOADS})
                        for size in args.sizes]
        for label, data, queries in datasets:
            if not args.schemaorg:
                label = benchmark.write_dataset(data, label)
            if args.mode == "commands":
                compare_commands(args, workspace, timer, results, data, label, queries)
            else:
                compare_servers(args, workspace, results, data, label, queries)
    if args.json:
        args.json.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
