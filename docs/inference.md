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
