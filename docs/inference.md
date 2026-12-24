# Inference

Run these commands from the repository root. They use the files in [`examples/`](../examples).

## N3 rules

```sh
./semantic infer examples/rules.n3
./semantic infer examples/rules.n3 --explain
```

`infer` applies forward `=>` rules whose conclusion variables all occur in their premises. It prints only new facts, using terms already present in the document. `--explain` adds the rule, premises, and variable bindings behind the first derivation found for each fact.

It does not evaluate N3 built-ins, nested or backward rules, collections, quoted facts, or fresh blank nodes in conclusions.

## RDFS

Use `--rdfs` with `query` or `validate --shapes` to infer facts in memory
before running the query or checking the shapes:

```sh
./semantic query examples/people.ttl --rdfs --schema examples/people-schema.ttl \
  -e 'SELECT ?name { ?person a foaf:Person ; foaf:name ?name }'
./semantic validate examples/people.ttl --rdfs --schema examples/people-schema.ttl \
  --shapes examples/people-shapes.ttl
```

The range of `foaf:knows` makes Carol a `foaf:Person`, so the query includes
her and SHACL reports her missing `foaf:age`. Omit `--schema` if the schema
triples are already in the data.

Use `infer --rdfs` to save the same graph as Turtle:

```sh
./semantic infer examples/people.ttl --rdfs --schema examples/people-schema.ttl > people-inferred.ttl
```

The graph contains both asserted and inferred triples. The optional `--schema`
file is parsed using its own format, base IRI, and blank-node scope.

To see why facts were inferred, add `--explain`:

```sh
./semantic infer examples/people.ttl --rdfs --schema examples/people-schema.ttl --explain
```

This prints a text report with the first derivation for each new fact. Each
derivation names its RDFS rule and references numbered premises, which may
themselves be inferred facts. In the example, `rdfs3` (range typing) takes
Alice's `foaf:knows` triple and the `foaf:knows` range declaration and infers
that the blank node representing Carol is a `foaf:Person`.

This mode supports subclass and subproperty transitivity, type and property
inheritance, and domain and range typing. It implements a subset of RDFS for
resource-valued schema declarations. It does not add axiomatic triples.
Range typing applies only to resource objects, since RDF literals cannot be
subjects. `infer` and `query --rdfs` require single-graph inputs. With
`validate --shapes`, use [`--graph IRI`](validation.md) to select a named graph
before applying inference.
