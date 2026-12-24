#!/usr/bin/env python3
"""Start semantic-serve on a free port and check it over real connections."""

import argparse
import concurrent.futures
import http.client
import json
import os
import pty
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
            check_reload(server, int(found[1]), data)
            server.send_signal(signal.SIGTERM)
            assert server.wait(timeout=10) == 0, "the server did not stop cleanly"
        finally:
            if server.poll() is None:
                server.kill()
                server.wait()
        check_standard_input(args.binary)
        check_closed_terminal(args.binary, data, signal_first=False)
        check_closed_terminal(args.binary, data, signal_first=True)
    print("semantic-serve: all checks passed")


def names(port):
    form = urllib.parse.urlencode({"query": "SELECT ?n { ex:s7 ex:name ?n }"})
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    connection.request("GET", f"/sparql?{form}", headers={"Accept": "text/csv"})
    reply = connection.getresponse()
    body = reply.read().decode()
    connection.close()
    assert reply.status == 200, (reply.status, body)
    return body.split()[1:]


def check_reload(server, port, data):
    def replace(text):
        with open(data + ".new", "w", encoding="utf-8") as out:
            out.write(text)
        os.replace(data + ".new", data)

    def reload():
        server.send_signal(signal.SIGHUP)
        return server.stderr.readline()

    # Queries keep working while a reload runs, and see either the old data or the new.
    header = "@prefix ex: <urn:ex:> .\n"
    replace(header + "".join(f'ex:s{i} ex:p {i} ; ex:name "new{i}" .\n' for i in range(20000)))
    with concurrent.futures.ThreadPoolExecutor(1) as pool:
        message = pool.submit(reload)
        seen = [names(port)]
        while not message.done():
            seen.append(names(port))
        assert message.result() == "reloaded: serving 40000 triples\n", message.result()
    assert all(found in (["n7"], ["new7"]) for found in seen), seen
    assert names(port) == ["new7"]

    # A file that does not load leaves the current data in place.
    replace(header + "ex:s7 ex:name .\n")
    assert "data.ttl:2:" in reload()
    assert server.stderr.readline() == "reload failed: still serving the previous data\n"
    assert names(port) == ["new7"]
    os.remove(data)
    assert "data.ttl" in reload()
    assert server.stderr.readline() == "reload failed: still serving the previous data\n"
    assert names(port) == ["new7"]
    replace(header + 'ex:s7 ex:name "fixed" .\n')
    assert reload() == "reloaded: serving 1 triples\n"
    assert names(port) == ["fixed"]


def check_standard_input(binary):
    server = subprocess.Popen([os.path.abspath(binary), "--port", "0", "--from", "turtle", "-"],
                              stdin=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        server.stdin.write('@prefix ex: <urn:ex:> . ex:s7 ex:name "piped" .')
        server.stdin.close()
        port = int(re.search(r":(\d+)/sparql", server.stderr.readline())[1])
        server.send_signal(signal.SIGHUP)
        assert server.stderr.readline() == "standard input cannot be read again\n"
        assert server.stderr.readline() == "reload failed: still serving the previous data\n"
        assert names(port) == ["piped"]
    finally:
        server.kill()
        server.wait()


def check_closed_terminal(binary, data, signal_first):
    # Closing the terminal must stop the server rather than leave it running unseen.
    terminal, side = pty.openpty()
    server = subprocess.Popen([os.path.abspath(binary), "--port", "0", data], stderr=side)
    try:
        os.close(side)
        text = b""
        while b"/sparql" not in text:
            text += os.read(terminal, 1000)
        if signal_first:
            server.send_signal(signal.SIGHUP)
            while b"reloaded" not in text:
                text += os.read(terminal, 1000)
            time.sleep(0.3)
            assert server.poll() is None, "the server stopped although its terminal is open"
        os.close(terminal)
        if not signal_first:
            server.send_signal(signal.SIGHUP)
        assert server.wait(timeout=10) == 0, "the server did not stop with its terminal"
    finally:
        if server.poll() is None:
            server.kill()
            server.wait()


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
