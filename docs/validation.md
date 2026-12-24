# SHACL validation preview

Run these commands from the repository root. They use the files in [`examples/`](../examples).

```sh
./semantic validate examples/people.ttl --shapes examples/people-shapes.ttl
./semantic validate examples/people.ttl --shapes examples/people-shapes.ttl --format turtle > report.ttl
```

The default report is readable text. `--format turtle` writes an RDF SHACL
validation report, including when the data does not conform. With `--shapes`,
exit status `0` means conforms, `1` means violations were found, and `2` means
validation could not complete. Multiple data files are merged into one graph.
The shapes file is loaded separately using its own extension and base IRI.

Add [`--rdfs`](inference.md#rdfs) to apply inference to the data graph before
checking the shapes. An optional `--schema FILE` supplies the RDF schema.

This preview supports node and class targets (including implicit class targets),
property shapes with predicate, inverse, and sequence paths, and `sh:minCount`, `sh:maxCount`, `sh:nodeKind`,
`sh:class`, `sh:datatype`, `sh:node`, and the SHACL Core logical constraints.
Class checks follow `rdfs:subClassOf` in the data graph. Datatype checks
require an exact datatype IRI match, including
`rdf:langString` for language-tagged literals. They also check lexical forms
for integers (including bounded integer types), decimals, floats, doubles,
booleans, and the date, time, and dateTime types supported by the SPARQL
engine. Other datatype IRIs are matched without lexical interpretation.
For each value, `sh:and` requires all listed shapes, `sh:or` requires at
least one, and `sh:xone` requires exactly one. `sh:not` rejects values that
conform to its referenced shape. Reports identify the outer logical
constraint, not the individual alternatives. For example, a property
can accept either a plain string or a language-tagged string:

```turtle
sh:or ( [ sh:datatype xsd:string ] [ sh:datatype rdf:langString ] )
```

Use `sh:node` to require each value to conform to another node shape. For
example, this property shape checks that each address has a postal code:

```turtle
ex:AddressProperty sh:path ex:address ; sh:node ex:AddressShape .
ex:AddressShape sh:property [ sh:path ex:postalCode ; sh:minCount 1 ] .
```

If the nested check fails, `sh:node` reports the offending address at the
outer shape. A nested `sh:property` instead reports the child shape's
violations against each value node.

Use `sh:path [ sh:inversePath ex:knows ]` to follow incoming edges or
`sh:path ( ex:address ex:postalCode )` to follow a chain. Paths can be
nested. Multiple routes to the same value count once, and Turtle reports
include the path expression as RDF. Alternative and repetition paths
and named graphs are unsupported.

Malformed lists, recursive shape or path references, nesting beyond 128
levels, and paths that expand to more than 4,096 steps are reported as errors.
