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

- **Read-only:** updates are refused. To change the data, edit the files and [reload](#reloading-data).
- **Access:** only programs on the same machine can connect, unless you pass `--host`. There is no authentication or TLS, so do not expose the server to the internet.
- **Limits:** a query that runs for 30 seconds or uses about 512 MB is stopped with status `503`. Change these with `--timeout` and `--memory`. Actual memory use can reach about twice the limit, and up to four queries run at once. Some queries that choose several graphs need a new index, and building it does not count toward either limit.
- **Long queries:** send these by `POST`. A `GET` request must fit in 8 KB, including its headers.
- **Browser tools:** websites cannot read replies unless you allow them, for example with `--allow-origin https://yasgui.org`. `--allow-origin '*'` lets every site you visit read the data.
- **RDF/XML:** graphs are sent as Turtle to clients that ask only for RDF/XML.

## Reloading data

To load changed files without a restart, send the server `SIGHUP`:

```sh
pkill -HUP semantic-serve
```

The server keeps answering from the old data until the new data is ready, then prints `reloaded` and the number of triples. If a file is missing or has a syntax error, it prints the problem and keeps the old data.

- It reads the same files it was started with. Data from standard input (`-`) cannot be reloaded.
- The old and new data are both in memory during a reload, and freed memory returns to the system slowly. Allow three to four times the usual amount, or more if you reload every second or so.
- If another program writes the files, have it write a new file and rename it into place, so that the server never reads half of one.
- Closing the terminal that the server runs in still stops it.
