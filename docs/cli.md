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

## Project files

Leaving a file out of a command can give an incomplete answer without an error. To avoid listing files each time, put a `semantic.ttl` in the project folder:

```turtle
@prefix ex: <https://example.org/ns#> .

[] :data "ontology.ttl", "data/**/*.ttl" ;
   :shapes "shapes/*.ttl" ;
   :check-terms true .
```

`draw`, `inspect`, `query`, `update`, and `validate` use it when you name no data files:

```sh
./semantic validate
./semantic query overdue.rq
./semantic query -e 'SELECT * { ?s a ex:Task }'
```

| Setting | Meaning |
| --- | --- |
| `:data` | The data files, including any ontology |
| `:shapes` | The SHACL shapes for `validate` |
| `:check-terms` | `true` to always use [`--check-terms`](validation.md#undefined-classes-and-properties) in `query` and `validate` |
| `:rdfs` | `true` to always use `--rdfs` in `draw`, `query`, and `validate`, except when `validate` has no shapes. `update` never infers |
| `:color` | The color of a class in [drawings](drawing.md#colors), written after the class: `ex:Person :color "blue" .` |
| `:drawing` | A [saved drawing](drawing.md#saved-drawings), to make with `draw NAME` |

- **Finding it:** commands look in the current folder, then in each folder above it, and use the first one they find. File names in it are relative to its own folder.
- **Patterns:** `*` stands for any text in a name, `?` for one character, and `**` for any number of folders. Hidden files are skipped, and so is the project file itself. A name or pattern that matches no files is an error.
- **Naming files yourself:** if a command names any data file, the project file is ignored. With only `--shapes`, `validate` checks the project's data against those shapes instead.
- **Prefixes:** queries can use the prefixes declared here, which take precedence over those in the data files. The settings themselves need no declaration. To use the empty prefix for your own terms, declare it and write the settings as `semantic:data`, `semantic:shapes`, and so on.
- `validate` prints the project file it used on standard error, unless you pass `--quiet`.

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
