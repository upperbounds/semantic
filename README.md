<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img src="docs/assets/banner-light.svg" alt="semantic: RDF tools for the command line" width="720">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/upperbounds/semantic/actions/workflows/ci.yml"><img src="https://github.com/upperbounds/semantic/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT license"></a>
</p>

# semantic

Query, convert, validate, and reason over RDF from the command line. `semantic` works directly on local files, with no database to set up. It is written in [Blood](https://github.com/anomalyco/blood), and its modules can also be used as a library.

- **Query** files with SPARQL, including property paths, aggregates, and subqueries.
- **Update** data with SPARQL and see the result, without changing the files.
- **Convert** between Turtle, TriG, JSON-LD, N-Quads, N-Triples, and Notation3, and from RDF/XML.
- **Draw** a graph, or an overview of its classes, as SVG, Mermaid, or Graphviz.
- **Compare and merge** datasets without tripping over blank node labels.
- **Infer** new facts from N3 rules or an RDFS schema, and see why each fact was derived.
- **Validate** graphs against a subset of SHACL.
- **Serve** files over HTTP as a read-only SPARQL endpoint.

> [!NOTE]
> The project is experimental. See [Current scope](#current-scope) for what is missing.

## Install

Download the [latest release](https://github.com/upperbounds/semantic/releases/latest) for your platform.

**Linux** on x86-64, with glibc 2.34 or newer (such as Ubuntu 22.04 or Debian 12):

```sh
curl -LO https://github.com/upperbounds/semantic/releases/download/v0.7.0/semantic-0.7.0-linux-x86_64.tar.gz
tar -xzf semantic-0.7.0-linux-x86_64.tar.gz
cd semantic-0.7.0-linux-x86_64
./semantic --help
```

**macOS** 15 or newer, on Apple silicon:

```sh
curl -LO https://github.com/upperbounds/semantic/releases/download/v0.7.0/semantic-0.7.0-macos-arm64.tar.gz
tar -xzf semantic-0.7.0-macos-arm64.tar.gz
cd semantic-0.7.0-macos-arm64
./semantic --help
```

The macOS executables are not notarized, so use `curl` as shown. macOS may block a copy downloaded with a browser.

Both archives also contain `semantic-serve`, the [SPARQL endpoint](docs/server.md).

### Build from source

You need a [Blood toolchain](https://github.com/anomalyco/blood) and Clang 16 or newer. The package is tested with Blood 0.0.25. Blood is pre-alpha, so other versions may need source changes.

```sh
blood build semantic_cli.main -o semantic
./semantic --help
```

Release builds add `--lto full`, which makes `semantic` 10% to 20% faster and slightly smaller. It takes a few times longer to build, and on Linux it needs `ld.lld`.

## Quickstart

These commands use the files in [`examples/`](examples). Run them from a copy of this repository, with `semantic` built or copied into its root.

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

**Draw it:**

```sh
./semantic draw examples/people.ttl > people.svg
```

<img src="docs/assets/people.svg" alt="Alice knows Bob and Carol. Each box lists the resource's class, name, and age." width="409">

For larger files, start with `--view schema`, or choose a part with `--around ex:alice`. See [Drawings](docs/drawing.md).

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
| `draw FILE...` | Draw the graph, or its classes with `--view schema` |
| `query DATA... QUERY.rq` | Run a SPARQL query from a file, or from `-e 'QUERY'` |
| `update DATA... CHANGE.ru` | Print the data as a SPARQL update would leave it, from a file or `-e 'UPDATE'` |
| `convert FILE --to FORMAT` | Convert a file to another format |
| `merge FILE... --to FORMAT` | Combine files, keeping their blank nodes apart |
| `validate FILE...` | Check that files parse, or validate an RDF graph with `--shapes FILE` |
| `compare LEFT RIGHT` | Test whether two datasets are equal, ignoring blank node labels |
| `infer FILE` | Derive new facts from N3 rules, or materialize an RDF graph with `--rdfs` |

To avoid listing files each time, describe a folder in a [project file](docs/cli.md#project-files). `draw`, `inspect`, `query`, `update`, and `validate` then need no data files.

Run `./semantic COMMAND --help` for every option. The [SPARQL reference](docs/sparql.md) covers supported query features and result formats.

A separate program, `semantic-serve`, answers queries over HTTP. See [SPARQL endpoint](docs/server.md).

## Formats

| Format | Name for `--to` and `--from` | File extensions |
| --- | --- | --- |
| Turtle | `turtle`, `ttl` | `.ttl`, `.turtle` |
| TriG | `trig` | `.trig` |
| JSON-LD | `jsonld`, `json-ld` | `.jsonld` |
| Notation3 | `n3` | `.n3` |
| N-Quads | `nquads`, `nq`, `n-quads` | `.nq`, `.nquads` |
| N-Triples | `ntriples`, `nt`, `n-triples` | `.nt`, `.ntriples` |
| RDF/XML (input only) | `rdfxml`, `rdf-xml`, `rdf/xml`, `rdf` | `.rdf`, `.owl` |

The input format comes from the file extension. Use `--from FORMAT` for other names and for standard input. RDF/XML can be read but not written. [Formats and scripting](docs/cli.md) covers named graphs, relative IRIs, machine-readable output, and exit statuses.

## Documentation

| Page | Contents |
| --- | --- |
| [SPARQL reference](docs/sparql.md) | Supported query and update features, result formats, and examples |
| [Formats and scripting](docs/cli.md) | Conversion rules, project files, standard input, output formats, and exit statuses |
| [Drawings](docs/drawing.md) | Views, choosing what to draw, and output formats |
| [SPARQL endpoint](docs/server.md) | Running `semantic-serve`, its limits, and access |
| [Validation](docs/validation.md) | The supported SHACL subset and reports |
| [Inference](docs/inference.md) | N3 rules, explanations, and RDFS |
| [Library](docs/library.md) | Calling the modules from Blood |
| [Comparison](docs/comparison.md) | Speed, memory, and features next to Oxigraph and Apache Jena |
| [Development](docs/development.md) | Tests, W3C conformance suites, and benchmarks |

## Current scope

JSON-LD support is limited to expanded documents and a subset of JSON-LD 1.1 with inline contexts. Remote contexts and features including `@reverse`, `@nest`, `@direction`, protected contexts, and several container modes are not implemented. N3-to-RDF conversion rejects variables, quoted formulas, literal subjects, non-IRI predicates, and other constructs that have no RDF dataset representation. RDF/XML input accepts entities declared inside the document, but never loads external ones, and rejects entities that contain markup.

SHACL and RDFS support are also partial; [Validation](docs/validation.md) and [Inference](docs/inference.md) list what each covers. SPARQL `SERVICE` and `LOAD` are not supported, and `semantic-serve` does not accept updates.

## Contributing

See [Development](docs/development.md) for the branch workflow and how to run the tests.

## License

[MIT](LICENSE)
