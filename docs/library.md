# Library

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
- A query that merges several graphs into its default graph, such as one with two `FROM` clauses, builds a new index each time it runs. So does one that combines `FROM` and `FROM NAMED` when the `FROM` graph has blank nodes. Other queries reuse the store's indexes.

To change data, parse an update and apply it to a dataset. The dataset you pass stays as it was, and an error returns no changes:

```blood
priv fn renamed(data: semantic.rdf.Dataset, text: str) -> semantic.rdf.Dataset
needs { std.sys.Clock, std.sys.Random } fails { semantic.syntax.ParseError, semantic.load.Error, semantic.sparql.LimitExceeded } {
    let changed = semantic.sparql.parse_update(text, "")?.apply(data, semantic.sparql.Limits {})?
    move changed.dataset
}
```

The result also counts the triples added and removed. Open a new `Store` to query it.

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

## Modules

The library is the package in `pkg/semantic`. Paths below start there.

Everything under `semantic.internal` can change without notice, so do not call it from another project. Blood has no visibility level for this, so the compiler does not stop you.

Turtle, TriG, N3, N-Quads, N-Triples, RDF/XML, and SPARQL report syntax errors as `semantic.syntax.ParseError`, with a line and column.

| File or folder | Purpose |
| --- | --- |
| `files.blood` | Loading files from disk by name |
| `load.blood`, `format.blood`, `syntax.blood` | Reading any supported format, with its prefixes, base, and errors |
| `store.blood` | A read-only dataset, indexed for repeated queries |
| `rdf/` | RDF triple and dataset types, and checked constructors |
| `iri.blood` | Absolute-IRI checks and reference resolution |
| `ntriples.blood`, `nquads.blood` | Line-oriented parsing and serialization |
| `turtle/`, `trig.blood` | Turtle and TriG parsing and readable output |
| `jsonld.blood` | JSON-LD expansion and expanded output |
| `rdfxml.blood` | RDF/XML parsing |
| `n3.blood`, `reasoner.blood` | N3 documents, forward inference, and explanations |
| `rdfs.blood` | RDFS materialization |
| `merge.blood`, `compare.blood` | Dataset merging and blank-node-aware comparison |
| `inspect.blood` | Dataset summaries |
| `drawing/` | Choosing what to draw, and SVG, Mermaid, and Graphviz output |
| `shacl.blood` | SHACL validation and RDF reports |
| `sparql/` | SPARQL parsing, evaluation, updates, and result formats |
| `internal/` | Code shared between modules and with the programs in `apps/`, such as the tokenizer |

Use `blood map --docs` for public signatures, or `blood show --docs SYMBOL` for one definition.
