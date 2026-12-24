# Comparison with Oxigraph and Apache Jena

How `semantic` compares with two established open source RDF tools in speed, memory, and features. Measured on 2026-12-24 with `semantic` at commit `02068e2` (after 0.3.0), Oxigraph 0.5.14, and Jena 6.4.0 on Java 21.0.13. The machine was an Apple M4 Pro with 24 GB of memory running macOS 27.3.

- **`semantic` is the fastest of the three for one-off commands on files**, on every query here.
- **As a server it is as fast or faster on lookups, joins, and paths.** Oxigraph is faster at grouping.
- **Memory is its weak point.** On the largest data here, its server uses about six times as much as Oxigraph's, which keeps data on disk.
- **The others have more features**, including RDF/XML, updates, and storage on disk.

## One-off commands

Median time in milliseconds for three runs, including startup and loading:

| 431,249 triples | semantic | Oxigraph | Jena |
| --- | ---: | ---: | ---: |
| Convert to N-Triples | 139 | 842 | 774 |
| Look up one subject | 155 | 747 | 1,293 |
| Selective join | 170 | 799 | 1,463 |
| Property path | 241 | 1,185 | failed |
| Grouped sort | 208 | 810 | 1,804 |

| 43,124 triples | semantic | Oxigraph | Jena |
| --- | ---: | ---: | ---: |
| Convert to N-Triples | 16 | 93 | 417 |
| Look up one subject | 16 | 80 | 510 |
| Selective join | 18 | 85 | 525 |
| Property path | 23 | 119 | 561 |
| Grouped sort | 22 | 86 | 650 |

| Schema.org 30.1 vocabulary | semantic | Oxigraph | Jena |
| --- | ---: | ---: | ---: |
| Superclasses of one class | 18 | 53 | 479 |
| Count properties by domain | 17 | 54 | 532 |
| Labels of all subclasses | 18 | 54 | 463 |

Oxigraph's command line can only query a database on disk, so its query times include loading one (738 ms at the largest size). Once loaded, its queries took 9 to 447 ms at that size, so it wins most repeated one-off queries over the same large file.

Peak memory in MiB:

| 431,249 triples | semantic | Oxigraph | Jena |
| --- | ---: | ---: | ---: |
| Convert to N-Triples | 174 | 11 | 343 |
| Look up one subject | 261 | 358 | 867 |
| Selective join | 273 | 358 | 918 |
| Property path | 382 | 358 | failed |
| Grouped sort | 318 | 358 | 873 |

Oxigraph converts as it reads, so it needs almost no memory for that. `semantic` loads the whole file first.

## Servers

Median time in milliseconds for repeated queries after a warmup, including HTTP:

| 431,249 triples | semantic | Oxigraph | Jena |
| --- | ---: | ---: | ---: |
| Load and start | 174 | 773 | 1,761 |
| Look up one subject | 0.1 | 0.1 | 0.5 |
| Selective join | 7.1 | 37 | 33 |
| Property path | 42 | 321 | failed |
| Grouped sort | 64 | 50 | 171 |
| Memory after the queries (MiB) | 398 | 62 | 974 |

| 43,124 triples | semantic | Oxigraph | Jena |
| --- | ---: | ---: | ---: |
| Load and start | 28 | 93 | 914 |
| Look up one subject | 0.2 | 0.2 | 0.6 |
| Selective join | 0.6 | 3.5 | 3.7 |
| Property path | 2.6 | 27 | 17 |
| Grouped sort | 5.8 | 4.5 | 9.2 |
| Memory after the queries (MiB) | 58 | 25 | 581 |

## Reading these results

- Apart from Schema.org, the data is generated. The property path follows one chain through every resource, which is far deeper than most real data. Jena's default stack overflows on it at the largest size.
- Every tool ran with its default settings. Java's memory use depends on its heap limit, and Oxigraph's server memory excludes files that the system caches.
- Each tool's answers had to match before its time was recorded.
- These are small to medium datasets that fit in memory. Data larger than memory, and Jena's own disk storage, are not tested.

## Features

What the other two offer that `semantic` does not, from their documentation:

| Feature | Oxigraph | Jena |
| --- | --- | --- |
| [RDF/XML](https://www.w3.org/TR/rdf-syntax-grammar/) input | Yes | Yes |
| Full JSON-LD 1.1 | Nearly | Not checked |
| Reading `.gz` files | Not checked | Yes |
| Explaining how a query runs | Yes | Yes |
| [Dataset canonicalization](https://www.w3.org/TR/rdf-canon/) | Yes | Not checked |
| SPARQL updates and `SERVICE` | Yes | Updates; `SERVICE` not checked |
| Storage on disk | Yes | Yes |
| SHACL constraints written in SPARQL | SHACL not listed | Yes |
| OWL reasoning | Not listed | Partial |

In return, `semantic` can explain each inferred fact from the command line (Jena can trace inferences through its Java API), reads N3 rules, and is a 2.3 MB executable. Oxigraph's is 16.7 MB, and Jena needs a Java runtime.

Sources: [Oxigraph](https://github.com/oxigraph/oxigraph), Jena's [input and output](https://jena.apache.org/documentation/io/), [commands](https://jena.apache.org/documentation/query/cmds.html), [SHACL](https://jena.apache.org/documentation/shacl/), [inference](https://jena.apache.org/documentation/inference/), and [Fuseki](https://jena.apache.org/documentation/fuseki2/) pages, and each tool's `--help`.

## Running it again

Download [Oxigraph](https://github.com/oxigraph/oxigraph/releases), and [Apache Jena and Fuseki](https://jena.apache.org/download/). Jena 6 needs Java 21 or later. Then build both executables and run each mode on an otherwise idle machine:

```sh
blood build semantic.main -o semantic
blood build semantic_server.main -o semantic-serve
python3 tests/compare_tools.py commands --oxigraph PATH --java PATH/bin/java \
  --jena apache-jena-6.4.0 --fuseki apache-jena-fuseki-6.4.0
```

Use `servers` in place of `commands` for the server results, and `--schemaorg FILE` for the Schema.org queries.
