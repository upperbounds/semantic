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
property shapes with IRI paths, and `sh:minCount`, `sh:maxCount`, `sh:nodeKind`,
`sh:class`, and `sh:datatype`. Class checks follow `rdfs:subClassOf` in the
data graph. Datatype checks require an exact datatype IRI match, including
`rdf:langString` for language-tagged literals. They also check lexical forms
for integers (including bounded integer types), decimals, floats, doubles,
booleans, and the date, time, and dateTime types supported by the SPARQL
engine. Other datatype IRIs are matched without lexical interpretation.
Unsupported features such as complex paths are reported as errors. Named
graphs are rejected.
