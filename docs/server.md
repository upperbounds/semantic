# SPARQL endpoint

`semantic-serve` is a separate program that answers queries over HTTP:

```sh
blood build semantic_server.main -o semantic-serve
./semantic-serve examples/people.ttl
curl --data-urlencode 'query=SELECT ?name { ?person foaf:name ?name }' http://127.0.0.1:3030/sparql
```

It follows the query part of the [SPARQL 1.1 Protocol](https://www.w3.org/TR/sparql11-protocol/), so existing SPARQL clients can use it. Queries can use the prefixes declared in the data, and the `Accept` header chooses the format:

| Query | Formats, default first |
| --- | --- |
| `SELECT` | JSON, XML, CSV, TSV |
| `ASK` | JSON, XML |
| `CONSTRUCT`, `DESCRIBE` | Turtle, N-Triples, JSON-LD |

- **Read-only:** files are loaded once at startup, and updates are refused. Restart the server to load changes.
- **Access:** only programs on the same machine can connect, unless you pass `--host`. There is no authentication or TLS, so do not expose the server to the internet.
- **Limits:** a query that runs for 30 seconds or uses about 512 MB is stopped with status `503`. Change these with `--timeout` and `--memory`. Actual memory use can reach about twice the limit, and up to four queries run at once. Building the index for a `FROM` query does not count toward either limit.
- **Long queries:** send these by `POST`. A `GET` request must fit in 8 KB, including its headers.
- **Not supported:** the `default-graph-uri` and `named-graph-uri` parameters. Use `FROM` in the query.
