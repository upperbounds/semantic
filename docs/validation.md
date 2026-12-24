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
and `sh:class`. Class checks follow `rdfs:subClassOf` in the data graph. Features
outside this subset, such as `sh:datatype` and complex paths, are reported as
errors. Named graphs are rejected.
