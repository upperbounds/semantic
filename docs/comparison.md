# Comparison with Oxigraph and Apache Jena

How `semantic` compares with two established open source RDF tools in speed, memory, and features. Measured on 2026-12-24 with `semantic` at commit `417e2b5` (after 0.3.0), Oxigraph 0.5.14, and Jena 6.4.0 on Java 21.0.13. The machine was an Apple M4 Pro with 24 GB of memory running macOS 27.3.

- **`semantic` is the fastest of the three for one-off commands on files**, on every query here.
- **As a server it is as fast or faster on lookups, joins, and paths.** Oxigraph is faster at grouping.
- **Memory is its weak point.** On the largest data here, its server uses about 4 times as much as Oxigraph's, which keeps data on disk.
- **The others have more features**, including updates over HTTP and storage on disk.

## One-off commands

Median time in milliseconds for three runs, including startup and loading:

| 431,249 triples | semantic | Oxigraph | Jena |
| --- | ---: | ---: | ---: |
| Convert to N-Triples | 133 | 866 | 809 |
| Look up one subject | 126 | 744 | 1,292 |
| Selective join | 133 | 797 | 1,351 |
| Property path | 149 | 1,201 | failed |
| Grouped sort | 182 | 807 | 1,788 |

| 43,124 triples | semantic | Oxigraph | Jena |
| --- | ---: | ---: | ---: |
| Convert to N-Triples | 15 | 90 | 413 |
| Look up one subject | 14 | 80 | 507 |
| Selective join | 14 | 85 | 525 |
| Property path | 16 | 121 | 574 |
| Grouped sort | 19 | 86 | 645 |

| Schema.org 30.1 vocabulary | semantic | Oxigraph | Jena |
| --- | ---: | ---: | ---: |
| Superclasses of one class | 14 | 50 | 449 |
| Count properties by domain | 14 | 51 | 494 |
| Labels of all subclasses | 13 | 51 | 450 |

Oxigraph's command line can only query a database on disk, so its query times include loading one (736 ms at the largest size). Once loaded, its queries took 9 to 465 ms at that size, so it wins most repeated one-off queries over the same large file.

Peak memory in MiB:

| 431,249 triples | semantic | Oxigraph | Jena |
| --- | ---: | ---: | ---: |
| Convert to N-Triples | 174 | 11 | 342 |
| Look up one subject | 107 | 356 | 842 |
| Selective join | 116 | 356 | 876 |
| Property path | 175 | 356 | failed |
| Grouped sort | 179 | 356 | 1,137 |

Oxigraph converts as it reads, so it needs almost no memory for that. `semantic` loads the whole file first.

## Servers

Median time in milliseconds for repeated queries after a warmup, including HTTP:

| 431,249 triples | semantic | Oxigraph | Jena |
| --- | ---: | ---: | ---: |
| Load and start | 133 | 753 | 1,656 |
| Look up one subject | 0.1 | 0.1 | 0.5 |
| Selective join | 4.5 | 37 | 33 |
| Property path | 25 | 303 | failed |
| Grouped sort | 56 | 49 | 167 |
| Memory after the queries (MiB) | 264 | 62 | 941 |

| 43,124 triples | semantic | Oxigraph | Jena |
| --- | ---: | ---: | ---: |
| Load and start | 22 | 90 | 871 |
| Look up one subject | 0.1 | 0.1 | 0.6 |
| Selective join | 0.5 | 3.5 | 3.6 |
| Property path | 1.9 | 27 | 16 |
| Grouped sort | 5.3 | 4.3 | 9.3 |
| Memory after the queries (MiB) | 30 | 25 | 597 |

## Reading these results

- Apart from Schema.org, the data is generated. The property path follows one chain through every resource, which is far deeper than most real data. Jena's default stack overflows on it at the largest size.
- Every tool ran with its default settings. Java's memory use depends on its heap limit, and Oxigraph's server memory excludes files that the system caches.
- Each tool's answers had to match before its time was recorded.
- These are small to medium datasets that fit in memory. Data larger than memory, and Jena's own disk storage, are not tested.

## Features

What the other two offer that `semantic` does not, from their documentation:

| Feature | Oxigraph | Jena |
| --- | --- | --- |
| [RDF/XML](https://www.w3.org/TR/rdf-syntax-grammar/) output (`semantic` only reads it) | Yes | Yes |
| Full JSON-LD 1.1 | Nearly | Not checked |
| Reading `.gz` files | Not checked | Yes |
| Explaining how a query runs | Yes | Yes |
| [Dataset canonicalization](https://www.w3.org/TR/rdf-canon/) | Yes | Not checked |
| Saving SPARQL updates, or accepting them over HTTP | Yes | Yes |
| SPARQL `SERVICE` | Yes | Not checked |
| Storage on disk | Yes | Yes |
| SHACL constraints written in SPARQL | SHACL not listed | Yes |
| OWL reasoning | Not listed | Partial |

In return, `semantic` can explain each inferred fact from the command line (Jena can trace inferences through its Java API), reads N3 rules, and is a 2.4 MB executable. Oxigraph's is 16.7 MB, and Jena needs a Java runtime.

Sources: [Oxigraph](https://github.com/oxigraph/oxigraph), Jena's [input and output](https://jena.apache.org/documentation/io/), [commands](https://jena.apache.org/documentation/query/cmds.html), [SHACL](https://jena.apache.org/documentation/shacl/), [inference](https://jena.apache.org/documentation/inference/), and [Fuseki](https://jena.apache.org/documentation/fuseki2/) pages, and each tool's `--help`.

## Running it again

Download [Oxigraph](https://github.com/oxigraph/oxigraph/releases), and [Apache Jena and Fuseki](https://jena.apache.org/download/). Jena 6 needs Java 21 or later. Then build both executables and run each mode on an otherwise idle machine:

```sh
blood build semantic_cli.main -o semantic
blood build semantic_serve.main -o semantic-serve
python3 tests/compare_tools.py commands --oxigraph PATH --java PATH/bin/java \
  --jena apache-jena-6.4.0 --fuseki apache-jena-fuseki-6.4.0
```

Use `servers` in place of `commands` for the server results, and `--schemaorg FILE` for the Schema.org queries.
