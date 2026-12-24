# semantic

Explore, convert, and query RDF and Notation3 files from the command line. `semantic` is written in [Blood](https://github.com/anomalyco/blood), and its modules can also be used as a library.

The project is experimental; see [Current scope](#current-scope) for what is missing.

## Install

You need a [Blood toolchain](https://github.com/anomalyco/blood) and Clang 16 or newer. The package is tested with Blood 0.0.21. Blood is pre-alpha, so other versions may need source changes.

```sh
blood build semantic.main -o semantic
./semantic --help
```

## Quickstart

These commands use the files in [`examples/`](examples).

**See what a file contains:**

```console
$ ./semantic inspect examples/people.ttl
Triples   9
Subjects  3

Classes, by instances (1)
         2  foaf:Person

Predicates, by triples (4)
         3  foaf:name
         2  <http://www.w3.org/1999/02/22-rdf-syntax-ns#type>
         2  foaf:age
         2  foaf:knows

Prefixes (2)
  ex: <https://example.com/>
  foaf: <http://xmlns.com/foaf/0.1/>
```

**Ask a question.** Queries can use the prefixes declared in the data:

```console
$ ./semantic query examples/people.ttl -e 'DESCRIBE ex:bob'
@prefix ex: <https://example.com/> .
@prefix foaf: <http://xmlns.com/foaf/0.1/> .

ex:bob a foaf:Person ;
    foaf:name "Bob" ;
    foaf:age 28 .
```

**Run a query from a file.** The query file comes after the data:

```console
$ ./semantic query examples/people.ttl examples/ages.rq
?name    ?age
-------  ----
"Alice"  34
"Bob"    28
"Carol"
(3 rows)
```

**Convert to another format:**

```sh
./semantic convert examples/people.ttl --to jsonld > people.jsonld
```

**Derive new facts from rules:**

```console
$ ./semantic infer examples/rules.n3
@prefix : <https://example.com/> .

:alice :ancestorOf :bob .
:bob :ancestorOf :carol .
:alice :ancestorOf :carol .
```

## Commands

| Command | Purpose |
| --- | --- |
| `inspect FILE...` | Count triples and list the main graphs, classes, predicates, and prefixes |
| `query DATA... QUERY.rq` | Run a SPARQL query from a file, or from `-e 'QUERY'` |
| `convert FILE --to FORMAT` | Convert a file to another format |
| `merge FILE... --to FORMAT` | Combine files, keeping their blank nodes apart |
| `validate FILE...` | Check that files parse, or validate an RDF graph with `--shapes FILE` |
| `compare LEFT RIGHT` | Test whether two datasets are equal, ignoring blank node labels |
| `infer FILE` | Derive new facts from N3 rules, or materialize an RDF graph with `--rdfs` |

Run `./semantic COMMAND --help` for every option. The [SPARQL reference](docs/sparql.md) covers supported query features and result formats.

## Formats

| Format | Name for `--to` and `--from` | File extensions |
| --- | --- | --- |
| Turtle | `turtle`, `ttl` | `.ttl`, `.turtle` |
| TriG | `trig` | `.trig` |
| JSON-LD | `jsonld`, `json-ld` | `.jsonld` |
| Notation3 | `n3` | `.n3` |
| N-Quads | `nquads`, `nq`, `n-quads` | `.nq`, `.nquads` |
| N-Triples | `ntriples`, `nt`, `n-triples` | `.nt`, `.ntriples` |

The input format comes from the file extension, in any letter case. For other names, including `.json`, pass `--from FORMAT`. RDF/XML is not supported.

- **Readable output:** Turtle, TriG, and N3 output keeps the source's prefixes and groups triples by subject. For one triple per line, use `ntriples` or `nquads`.
- **Named graphs:** TriG, JSON-LD, and N-Quads can hold them. Converting named graphs to any other format is an error. N-Quads cannot represent an empty named graph.
- **Relative IRIs:** these resolve against the file's own location unless you pass `--base IRI`. Standard input has no location, so it needs `--base` or a base declared in the document.

## Scripts, CI, and agents

Use `-` to read standard input, with `--from` to name its format:

```sh
curl -s https://example.com/data.ttl | ./semantic query - --from turtle -e 'ASK { ?s ?p ?o }'
```

Results go to standard output; errors and warnings go to standard error. For output that programs read, choose a format explicitly: `query --format json` writes W3C SPARQL Results JSON for `SELECT` and `ASK`, and `inspect --format json` writes a single JSON object. Without `--format`, `SELECT` prints a table in a terminal and TSV everywhere else.

| Exit status | Meaning |
| --- | --- |
| `0` | Success; for `compare`, the datasets are equal |
| `1` | A file or query failed; for `compare`, the datasets differ |
| `2` | Incorrect usage, including an unrecognized input format; for `compare`, any error |

A query that finds nothing, or an `ASK` that answers `false`, still exits `0`.

## SPARQL endpoint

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
- **Limits:** a query that runs for 30 seconds or uses about 512 MB is stopped with status `503`. Change these with `--timeout` and `--memory`. Actual memory use can reach about twice the limit, and up to four queries run at once. Building the index for a query that uses `FROM`, `default-graph-uri`, or `named-graph-uri` does not count toward either limit.
- **Long queries:** send these by `POST`. A `GET` request must fit in 8 KB, including its headers.
- **Browser tools:** websites cannot read replies unless you allow them, for example with `--allow-origin https://yasgui.org`. `--allow-origin '*'` lets every site you visit read the data.
- **RDF/XML:** graphs are sent as Turtle to clients that ask only for RDF/XML.

## SHACL validation preview

```sh
./semantic validate examples/people.ttl --shapes examples/people-shapes.ttl
./semantic validate examples/people.ttl --shapes examples/people-shapes.ttl --format turtle > report.ttl
```

The default report is readable text. `--format turtle` writes an RDF SHACL
validation report, including when the data does not conform. With `--shapes`,
exit status `0` means conforms, `1` means violations were found, and `2` means
validation could not complete. Multiple data files are merged into one graph.
The shapes file is loaded separately using its own extension and base IRI.

This preview supports node and class targets (including implicit class targets),
property shapes with IRI paths, and `sh:minCount`, `sh:maxCount`, `sh:nodeKind`,
and `sh:class`. Class checks follow `rdfs:subClassOf` in the data graph. Features
outside this subset, such as `sh:datatype` and complex paths, are reported as
errors. Named graphs are rejected.

## N3 inference

`infer` applies forward `=>` rules whose conclusion variables all occur in their premises. It prints only new facts, using terms already present in the document. `--explain` adds the rule, premises, and variable bindings behind the first derivation found for each fact.

It does not evaluate N3 built-ins, nested or backward rules, collections, quoted facts, or fresh blank nodes in conclusions.

## RDFS inference

```sh
./semantic infer examples/people.ttl --rdfs --schema examples/people-schema.ttl > people-inferred.ttl
./semantic validate people-inferred.ttl --shapes examples/people-shapes.ttl
```

`--rdfs` writes one Turtle graph with both asserted and inferred triples.
`--schema` optionally adds a separate RDF file, preserving the two files'
blank-node scopes. In this example, the range of `foaf:knows` makes Carol a
`foaf:Person`, so SHACL reports her missing `foaf:age`.

This mode supports subclass and subproperty transitivity, type and property
inheritance, and domain and range typing. It implements a subset of RDFS for
resource-valued schema declarations. It does not add axiomatic triples.
Range typing applies only to resource objects, since RDF literals cannot be
subjects. Inputs with named graphs are rejected.

## Library

The command line is a thin layer over modules you can call from Blood. To query data, load it into a `Store`, which indexes it once and can then answer any number of queries:

```blood
priv fn names(text: str) -> Vec<str> needs { std.sys.Clock, std.sys.Random } fails { semantic.load.Error } {
    let store = semantic.store.Store.open(semantic.load.parse(text, .Turtle, "")?)
    let .Rows(result) = store.run("SELECT ?name { ?person foaf:name ?name }")? else { return [] }
    let .Some(name) = result.column("name") else { return [] }
    let names: Vec<str> = []
    for row in result.rows {
        if row[name] is .Some(.Value(literal)) { names.push(literal.lexical.clone()) }
    }
    move names
}
```

- `semantic.load.parse` reads text in any supported format. Loading and querying fail with the same error type, `semantic.load.Error`.
- `run` answers with `.Rows` for `SELECT`, `.Boolean` for `ASK`, and `.Graph` for `CONSTRUCT` and `DESCRIBE`.
- To repeat a query, parse it once with `prepare` and pass it to `run_query`. A prepared query also lists `warnings` about likely mistakes.
- `run_within` stops a query that passes a time or memory limit, for queries you do not trust.
- A store is read-only, so several threads can query it at once.
- Queries with `FROM` clauses build a new index each time they run.

To create data, use the checked constructors:

```blood
priv fn person(iri: str, name: str, age: i64) -> Vec<semantic.rdf.Triple> fails { semantic.rdf.InvalidTerm } {
    let node = semantic.rdf.Node.iri(iri)?
    [
        semantic.rdf.Triple.new(node.clone(), "http://xmlns.com/foaf/0.1/name", .Value(semantic.rdf.Literal.string(name)))?,
        semantic.rdf.Triple.new(node.clone(), "http://xmlns.com/foaf/0.1/age", .Value(semantic.rdf.Literal.integer(age)))?,
    ]
}
```

They reject relative or malformed IRIs, blank node labels, and language tags. `Literal` also has `boolean`, `tagged` for text in a language, and `typed` for any other datatype. Building the enums and structs directly skips these checks, and the writers do not repeat them.

| File | Purpose |
| --- | --- |
| `load.blood`, `format.blood` | Reading any supported format, with its prefixes and base |
| `store.blood` | A read-only dataset, indexed for repeated queries |
| `rdf.blood`, `rdf_terms.blood`, `rdf_language.blood` | RDF triple and dataset types, and checked constructors |
| `iri.blood` | Absolute-IRI checks and reference resolution |
| `ntriples.blood`, `nquads.blood` | Line-oriented parsing and serialization |
| `turtle.blood`, `turtle_write.blood`, `trig.blood` | Turtle and TriG parsing and readable output |
| `jsonld.blood`, `jsonld_context.blood` | JSON-LD expansion, contexts, and expanded output |
| `n3.blood`, `reasoner.blood` | N3 documents, forward inference, and explanations |
| `rdfs.blood` | RDFS materialization |
| `merge.blood`, `compare.blood` | Dataset merging and blank-node-aware comparison |
| `inspect.blood` | Dataset summaries |
| `shacl.blood` | SHACL validation and RDF reports |
| `sparql*.blood`, `matching.blood` | SPARQL parsing, evaluation, and result formats |
| `main.blood` | Command-line interface |
| `server/` | The `semantic-serve` package. It is separate so that the library does not depend on networking |

Use `blood map --docs` for public signatures, or `blood show --docs SYMBOL` for one definition.

## Current scope

JSON-LD support is limited to expanded documents and a subset of JSON-LD 1.1 with inline contexts. Remote contexts and features including `@reverse`, `@nest`, `@direction`, protected contexts, and several container modes are not implemented. N3-to-RDF conversion rejects variables, quoted formulas, literal subjects, non-IRI predicates, and other constructs that have no RDF dataset representation.

## Development

See [Development](docs/development.md) for tests, W3C conformance suites, and benchmarks.
