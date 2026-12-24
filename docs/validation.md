# SHACL validation preview

Run these commands from the repository root. They use the files in [`examples/`](../examples).

```sh
./semantic validate examples/people.ttl --shapes examples/people-shapes.ttl
./semantic validate examples/people.ttl --shapes examples/people-shapes.ttl --format turtle > report.ttl
```

The default report is readable text. `--format turtle` writes an RDF SHACL
validation report, including when the data does not conform. With `--shapes`,
exit status `0` means conforms, `1` means violations were found, and `2` means
validation could not complete. The shapes file is loaded separately using its
own extension and base IRI.

To validate one named data graph, pass its absolute IRI:

```sh
./semantic validate dataset.trig --graph https://example.org/people \
  --shapes examples/people-shapes.ttl
```

`--graph` works with datasets such as TriG and N-Quads. Multiple data files
are merged before graph selection; the default graph and other named graphs
are excluded. Without `--graph`, the data must contain only a default graph.

Add [`--rdfs`](inference.md#rdfs) to apply inference to the data graph before
checking the shapes. An optional `--schema FILE` supplies a separate RDF
schema. With `--graph`, only the selected data graph and that schema
participate in inference.

This preview supports node and class targets (including implicit class targets),
`sh:targetSubjectsOf` and `sh:targetObjectsOf`, all SHACL Core path forms,
and the `sh:minCount`, `sh:maxCount`, `sh:nodeKind`, `sh:class`, `sh:datatype`,
`sh:node`, `sh:in`, `sh:hasValue`, and logical constraints.
Class checks follow `rdfs:subClassOf` in the data graph. Datatype checks
require an exact datatype IRI match, including
`rdf:langString` for language-tagged literals. They also check lexical forms
for integers (including bounded integer types), decimals, floats, doubles,
booleans, and the date, time, and dateTime types supported by the SPARQL
engine. Other datatype IRIs are matched without lexical interpretation.

Use `sh:in` for a list of allowed terms and `sh:hasValue` to require one
specific term. Both compare RDF terms exactly, so typed literals are not
coerced. For example:

```turtle
ex:StatusShape sh:targetSubjectsOf ex:status ;
    sh:property [
        sh:path ex:status ;
        sh:in ( "draft" "published" ) ;
        sh:message "Use draft or published."@en ;
        sh:severity sh:Warning
    ] .
```

`sh:minLength` and `sh:maxLength` count Unicode code points. `sh:pattern`
and `sh:flags` use the same regex syntax as SPARQL `REGEX`. `sh:languageIn`
uses basic language ranges such as `en` for `en` and `en-GB`; `sh:uniqueLang`
requires at most one distinct value per nonempty language tag.

Use `sh:minInclusive`, `sh:minExclusive`, `sh:maxInclusive`, and
`sh:maxExclusive` to bound values, or `sh:lessThan` and
`sh:lessThanOrEquals` to compare two properties. An incomparable value
fails the comparison. `sh:equals` and `sh:disjoint` instead compare sets
of exact RDF terms.

Use `sh:closed true` to reject predicates that are not listed as direct
IRI paths on the shape's `sh:property` shapes. Add `sh:ignoredProperties`
for exceptions such as `( rdf:type )`. The validation result identifies
the unexpected predicate as its path.

Use `sh:qualifiedValueShape` with `sh:qualifiedMinCount` and/or
`sh:qualifiedMaxCount` to count only values that conform to a particular
shape. For example, require at least one billing address without putting
a minimum on shipping addresses. With `sh:qualifiedValueShapesDisjoint true`,
values that also conform to a sibling qualifier do not count.

Reports carry the shape's severity and copy its custom messages, including
language tags, into Turtle. A warning or info result still counts as
nonconforming. `sh:deactivated true` disables validation by that shape,
including when it is referenced from another shape.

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
`sh:path ( ex:address ex:postalCode )` to follow a chain. Use
`sh:alternativePath` for a list of alternatives, or `sh:zeroOrOnePath`,
`sh:zeroOrMorePath`, and `sh:oneOrMorePath` for repetition. Paths can be
nested. Multiple routes to the same value count once, and Turtle reports
include the path expression as RDF.

Malformed lists, recursive shape or path references, nesting beyond 128
levels, and paths that expand to more than 4,096 steps are reported as errors.

## SHACL 1.0 conformance

The [pinned W3C Core audit](development.md#tests) passes 95 of 98 cases.
The remaining cases are:

| Fixture | Gap |
| --- | --- |
| `complex/shacl-shacl.ttl` | The meta-validation shapes use vocabulary declarations starting with `sh:prefix` that the validator does not support. |
| `path/path-complex-002.ttl` | Validation finds all four expected violations. The report preserves shared path blank nodes where the fixture uses separate copies of the equivalent path, so strict graph comparison differs. |
| `property/nodeKind-001.ttl` | Validation completes, but blank-node graph comparison of the reports exceeds the runner's timeout. |

The selected CI suite covers 74 cases. Full SHACL Core conformance is
not claimed.
