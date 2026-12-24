# Formats and scripting

For a first look at the commands, start with the [README](../README.md). Run `./semantic COMMAND --help` for every option.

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

The input format comes from the file extension, in any letter case. For other names, including `.json` and `.xml`, pass `--from FORMAT`.

- **Readable output:** Turtle, TriG, and N3 output keeps the source's prefixes and groups triples by subject. For one triple per line, use `ntriples` or `nquads`.
- **Named graphs:** TriG, JSON-LD, and N-Quads can hold them. Converting named graphs to any other format is an error. N-Quads cannot represent an empty named graph.
- **Relative IRIs:** these resolve against the file's own location unless you pass `--base IRI`. Standard input has no location, so it needs `--base` or a base declared in the document.
- **RDF/XML:** this can be read but not written, so `--to rdfxml` is an error. Some `.owl` files hold another syntax. For one in Turtle, pass `--from turtle`; OWL/XML, functional, and Manchester syntax are not supported.
- **RDF/XML entities:** entities that the document declares itself, such as `&xsd;`, work in text and attributes. External entities and DTDs are never loaded, and expansion stops with an error at 16 levels or at about 1 MB plus 10 times the size of the document. Entities that contain markup, and default attribute values in a `DOCTYPE`, are errors.
- **XML literals:** `rdf:parseType="Literal"` content is stored as exclusive canonical XML, with its comments.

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
