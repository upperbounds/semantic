#!/usr/bin/env python3
"""Start semantic-serve on a free port and check it over real connections."""

import argparse
import concurrent.futures
import http.client
import json
import os
import re
import signal
import subprocess
import tempfile
import time
import urllib.parse

# Compares every pair of rows but keeps almost nothing.
SLOW = "ASK { ?s ex:p ?n FILTER EXISTS { ?x ex:p ?y FILTER(?y + ?n < 0) } }"
LARGE = "SELECT * { ?a ?b ?c . ?d ?e ?f }"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        data = os.path.join(folder, "data.ttl")
        with open(data, "w", encoding="utf-8") as out:
            out.write("@prefix ex: <urn:ex:> .\n")
            out.writelines(f'ex:s{i} ex:p {i} ; ex:name "n{i}" .\n' for i in range(10000))
        server = subprocess.Popen(
            [os.path.abspath(args.binary), "--port", "0", "--timeout", "1", "--memory", "100",
             "--allow-origin", "https://client.example", data],
            stderr=subprocess.PIPE, text=True,
        )
        try:
            line = server.stderr.readline()
            found = re.search(r"serving 20000 triples at http://127\.0\.0\.1:(\d+)/sparql", line)
            assert found, f"unexpected startup message: {line!r}"
            check(int(found[1]))
            server.send_signal(signal.SIGTERM)
            assert server.wait(timeout=10) == 0, "the server did not stop cleanly"
        finally:
            if server.poll() is None:
                server.kill()
                server.wait()
    print("semantic-serve: all checks passed")


def check(port):
    def ask(query, method="GET", accept="application/sparql-results+json"):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        form = urllib.parse.urlencode({"query": query})
        if method == "POST":
            connection.request("POST", "/sparql", form, {
                "Accept": accept, "Content-Type": "application/x-www-form-urlencoded"})
        else:
            connection.request(method, f"/sparql?{form}", headers={"Accept": accept})
        reply = connection.getresponse()
        body = reply.read().decode()
        connection.close()
        return reply.status, reply.getheader("Content-Type"), body

    one = "SELECT ?n { ex:s7 ex:name ?n }"
    for method in ("GET", "POST"):
        status, kind, body = ask(one, method)
        assert (status, kind) == (200, "application/sparql-results+json"), (status, kind, body)
        assert json.loads(body)["results"]["bindings"][0]["n"]["value"] == "n7"
    status, _, body = ask(one, "HEAD")
    assert status == 200 and body == ""
    assert ask("SELECT nonsense")[0] == 400
    assert ask(one, "DELETE")[0] == 405
    rows = ask("SELECT * { ?s ?p ?o }", accept="text/csv")[2]
    assert rows.count("\r\n") == 20001

    # Only the allowed website may read replies in a browser.
    for origin, allowed in (("https://client.example", "https://client.example"), ("https://other.example", None)):
        for method in ("GET", "OPTIONS"):
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
            headers = {"Origin": origin}
            if method == "OPTIONS":
                headers["Access-Control-Request-Method"] = "POST"
            connection.request(method, "/sparql", headers=headers)
            reply = connection.getresponse()
            reply.read()
            connection.close()
            assert reply.getheader("Access-Control-Allow-Origin") == allowed, (method, origin, reply.getheaders())

    # One connection can carry several queries.
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    for _ in range(3):
        connection.request("GET", "/sparql?" + urllib.parse.urlencode({"query": "ASK {}"}))
        assert json.loads(connection.getresponse().read())["boolean"] is True
    connection.close()

    status, _, body = ask(LARGE)
    assert status == 503 and "memory limit" in body, (status, body)

    # A slow query is stopped, and quick ones are answered while it runs.
    with concurrent.futures.ThreadPoolExecutor(20) as pool:
        start = time.monotonic()
        slow = pool.submit(ask, SLOW)
        time.sleep(0.1)
        quick = list(pool.map(lambda _: ask(one)[0], range(100)))
        quick_time = time.monotonic() - start
        assert quick == [200] * 100, quick
        assert not slow.done(), "the slow query finished too early to test concurrency"
        status, _, body = slow.result()
        slow_time = time.monotonic() - start
    assert status == 503 and "time limit" in body, (status, body)
    assert slow_time < 5, f"the slow query took {slow_time:.1f} s to stop"
    print(f"100 queries answered in {quick_time - 0.1:.3f} s beside a slow one, stopped after {slow_time:.2f} s")


if __name__ == "__main__":
    main()
