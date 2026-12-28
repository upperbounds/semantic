# Development

Run these commands from the repository root.

## Branches and pull requests

Start changes on a short-lived branch from the latest `main`. Push that branch and open a pull request targeting `main`. Merge through the pull request after **Build and test (Linux)** and **Build and test (macOS)** pass.

GitHub Actions checks, tests, and builds with Blood 0.0.25 on Linux x86-64 and Apple silicon macOS on pull requests and pushes to `main`. The workflow run includes downloadable `semantic-linux-x86_64` and `semantic-macos-arm64` artifacts. Extract the `.tar.gz` inside one to get the `semantic` and `semantic-serve` executables, with their license files.

`workspace.blood` pins the same Blood version for local work. When updating Blood, change the pin with `blood toolchain use X.Y.Z` along with `BLOOD_VERSION` and the archive checksums in `.github/workflows/ci.yml`, then run `blood pkg update`.

## Releases

1. In a pull request, set the new version in the three `package.blood` files, `apps/semantic/main.blood`, `apps/semantic-serve/main.blood`, and the Linux and macOS download commands in `README.md`.
2. After it merges and CI passes, tag that commit on `main` and push the tag:

   ```sh
   git fetch origin
   git tag v0.7.0 origin/main
   git push origin v0.7.0
   ```

3. The **Release** workflow checks that the versions match the tag, runs CI, and creates a draft release with the Linux and macOS archives and their checksums.
4. Edit the generated notes on GitHub, then publish the draft. The README's download links do not work until then.
5. In another pull request, set the next version with `-dev`, such as `0.8.0-dev`, in the `package.blood` and `main.blood` files. Leave the README, which links to the release. This way, `--version` tells a build of `main` from the release before it.

The macOS executables have only an ad hoc signature and are not notarized. Gatekeeper may block them if the archive is downloaded with a browser, so the install instructions should use `curl`.

## Packages

The repository is a workspace with three packages:

| Folder | Package | Contents |
| --- | --- | --- |
| `pkg/semantic/` | `semantic` | The library |
| `apps/semantic/` | `semantic-cli` | The `semantic` command |
| `apps/semantic-serve/` | `semantic-serve` | The SPARQL endpoint |

Keep networking dependencies out of the library: every project that uses the library would have to approve their access.

## Tests

```sh
blood test
blood check
blood lint
```

Check the HTTP server over real connections:

```sh
blood build semantic_serve.main -o semantic-serve
python3 tests/server_protocol.py --binary ./semantic-serve
```

Run the pinned W3C suites against a built executable. The SPARQL runner requires RDFLib 7.6 or later; `tests/requirements.txt` pins the version CI uses:

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install --require-hashes -r tests/requirements.txt
python3 tests/n3_conformance.py --binary ./semantic
python3 tests/jsonld_conformance.py --binary ./semantic
python3 tests/rdfxml_conformance.py --binary ./semantic
python3 tests/sparql_conformance.py --binary ./semantic
python3 tests/shacl_conformance.py --binary ./semantic
```

CI runs the full SHACL Core manifest on both platforms and the other four suites on Linux only, because both platforms build the same engine source. A regression in any of them fails the build.

Use `--selected` to run a smaller SHACL regression selection locally.

Each runner fetches its pinned suite unless `--suite PATH` supplies a checkout at the required revision. The N3, JSON-LD, and RDF/XML runners accept `--jobs N`. The SPARQL runner accepts `--compare-rdflib` to also compare RDFLib's evaluator against the W3C results. The RDF/XML runner covers every case in its manifest. The SPARQL runner also covers every update test except the nine that need `LOAD`. For the selected JSON-LD and SPARQL query cases, see `tests/jsonld_cases.json` and `tests/sparql_cases.json`.

## SPARQL benchmark

CI and release builds use `--lto full`. Without it, adding code anywhere can change which functions the compiler inlines, and so the speed of code that did not change. Use it for both builds when comparing speed. The results below came from builds without it.

```sh
blood build semantic_cli.main --lto full -o semantic
python3 tests/sparql_benchmark.py
python3 tests/sparql_benchmark.py --sizes 1000 4000 10000 --repeats 5 --json > benchmark.json
```

The runner generates deterministic Turtle datasets at each size and verifies the complete output of six default workloads:

- **Selective join:** join two properties for the roughly 1 in 16 resources that match a marker.
- **Property path:** follow a transitive chain with shortcut edges from one bound starting node.
- **Grouped sort:** sum values in buckets and sort the totals, with ties broken by bucket IRI.
- **Parse only:** run `validate` and check the reported triple count. No query index is built, and the report shows 0 rows.
- **Subject lookup:** list the properties of one resource, so loading and indexing take most of the time.
- **RDFS query:** use `--rdfs` and a small separate schema to find the roughly 1 in 16 marked resources by an inferred type and property. The triple count excludes the three schema triples and all inferred triples.

Measurements include starting the CLI, parsing the inputs, any inference and query evaluation, and writing the output. Dataset generation, result verification, and the default one warmup per workload and size are excluded. The table reports median elapsed time and the largest peak RSS among measured runs; `--json` includes every sample. Use `--binary` to compare builds on the same machine, `--workload` to rerun a single query shape, and `--warmups` to change the warmup count. The runner needs Python 3.9+ and a C compiler (`CC` or `cc`) on Linux or macOS; it uses no network or third-party Python packages.

The report also gives the size in bytes of the `semantic` executable being measured. Add `--server-binary` to include `semantic-serve`, which is not run:

```sh
blood build semantic_serve.main -o semantic-serve
python3 tests/sparql_benchmark.py --server-binary ./semantic-serve
```

### Index memory

The query index stores each distinct term once and refers to it by a 4-byte ID. This table compares version 0.3.0 (engine source `08d649f`) with the first version of that index (`417e2b5`, which also stops early for `LIMIT` and `ASK`). Both were built with `blood build` on an Apple M4 Pro with 24 GB of memory running macOS 27.3 (Blood 0.0.22, Python 3.15.3). Each measurement used one warmup and five timed runs:

```sh
python3 tests/sparql_benchmark.py --server-binary ./semantic-serve --sizes 10000 100000 --repeats 5
```

| Triples | Workload | Time before (ms) | Time after (ms) | Peak RSS before (MiB) | Peak RSS after (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 43,124 | Selective join | 17.60 | 14.11 | 32.9 | 16.0 |
| 43,124 | Property path | 22.17 | 15.18 | 42.6 | 21.2 |
| 43,124 | Grouped sort | 21.28 | 17.93 | 36.2 | 22.2 |
| 43,124 | Parse only | 11.54 | 10.56 | 12.5 | 12.6 |
| 43,124 | Subject lookup | 16.69 | 13.50 | 30.0 | 15.2 |
| 43,124 | RDFS query | 32.13 | 26.70 | 64.9 | 41.1 |
| 431,249 | Selective join | 164.74 | 127.40 | 273.2 | 116.0 |
| 431,249 | Property path | 240.91 | 147.38 | 381.1 | 175.2 |
| 431,249 | Grouped sort | 208.84 | 176.92 | 320.6 | 178.3 |
| 431,249 | Parse only | 98.25 | 90.59 | 84.5 | 84.5 |
| 431,249 | Subject lookup | 152.86 | 121.93 | 260.9 | 107.2 |
| 431,249 | RDFS query | 352.20 | 282.62 | 615.9 | 437.7 |

The `semantic` executable grew from 2,273,226 to 2,289,785 bytes, and `semantic-serve` from 2,806,775 to 2,806,806.

### RDFS memory

RDFS inference stores terms the same way, and adds inferred facts to the loaded graph instead of copying it. This table compares the RDFS query in version 0.4.0 (engine source `34256d0`) with `e78f258`, on the same machine as above. The builds took turns, with two rounds of one warmup and five timed runs each. Times are medians of all ten runs:

| Triples | Time before (ms) | Time after (ms) | Peak RSS before (MiB) | Peak RSS after (MiB) |
| ---: | ---: | ---: | ---: | ---: |
| 43,124 | 27.90 | 20.08 | 41.1 | 18.8 |
| 431,249 | 305.28 | 202.67 | 442.9 | 163.9 |

The other default workloads stayed within 4% on time and used the same memory. The `semantic` executable grew from 2,289,786 to 2,389,275 bytes, mostly for RDF/XML input.

### Initial baseline

Engine source `082116b`, built with `blood build` on an AMD Ryzen 7 255 running x86-64 Linux 7.3.9 (Blood 0.0.20, Python 3.14.10, GCC 16.2.1 for the timing helper). Each measurement used one warmup and three timed runs. It covers the three workloads that existed then.

| Resources | Triples | Workload | Median time (ms) | Max peak RSS (MiB) |
| ---: | ---: | --- | ---: | ---: |
| 1,000 | 4,312 | Selective join | 4.12 | 6.48 |
| 1,000 | 4,312 | Property path | 5.65 | 6.87 |
| 1,000 | 4,312 | Grouped sort | 4.35 | 6.44 |
| 4,000 | 17,249 | Selective join | 25.49 | 17.73 |
| 4,000 | 17,249 | Property path | 16.92 | 20.80 |
| 4,000 | 17,249 | Grouped sort | 16.25 | 21.54 |
| 10,000 | 43,124 | Selective join | 112.79 | 44.95 |
| 10,000 | 43,124 | Property path | 39.08 | 46.92 |
| 10,000 | 43,124 | Grouped sort | 35.17 | 44.88 |

The selective join had the largest increase in elapsed time across these sizes. These measurements are a reference for comparison on the same machine, rather than pass/fail thresholds.

### More path starts and small result pages

These opt-in workloads compare the original queries with a path seeded by up to 16 bound starting nodes and the same grouped sort with `LIMIT 10`:

```sh
python3 tests/sparql_benchmark.py --sizes 1000 4000 10000 --repeats 5 \
  --workload property-path --workload property-path-many-starts
python3 tests/sparql_benchmark.py --sizes 10000 50000 100000 --repeats 5 \
  --workload grouped-sort --workload grouped-sort-limit
```

On the same machine, with engine source `eeebf55`, one warmup, and five timed runs:

| Resources | Workload | Rows | Median time (ms) | Max peak RSS (MiB) |
| ---: | --- | ---: | ---: | ---: |
| 10,000 | Property path | 9,999 | 39.38 | 49.19 |
| 10,000 | Property path, 16 starts | 159,864 | 109.44 | 137.13 |
| 100,000 | Grouped sort | 12,500 | 358.37 | 256.76 |
| 100,000 | Grouped sort, limit 10 | 10 | 363.47 | 256.71 |

Removing `ORDER BY` from the grouped query with `LIMIT 10` changed median time from 354.24 to 349.54 ms, with essentially unchanged peak RSS. On this workload the full sort is a small share of end-to-end cost.

### Stopping early

Two more opt-in workloads cover queries that need only some of the rows: the 16-start path with `LIMIT 10`, and an `ASK` that joins two properties.

```sh
python3 tests/sparql_benchmark.py --sizes 10000 100000 --repeats 5 \
  --workload property-path-many-starts-limit --workload ask
```

On the M4 Pro above, before (`08d649f`) and after (`02068e2`) the evaluator learned to stop early:

| Triples | Workload | Time before (ms) | Time after (ms) | Peak RSS before (MiB) | Peak RSS after (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 43,124 | 16 starts, limit 10 | 42.26 | 19.87 | 78.3 | 35.8 |
| 43,124 | `ASK` | 19.18 | 16.82 | 35.5 | 32.4 |
| 431,249 | 16 starts, limit 10 | 619.71 | 196.47 | 769.1 | 311.7 |
| 431,249 | `ASK` | 189.81 | 160.32 | 300.0 | 267.3 |

Most of the remaining time goes to loading and indexing.

## Comparison with other tools

`tests/compare_tools.py` times `semantic` against Oxigraph and Apache Jena. See [Comparison](comparison.md) for the results and how to run it.

## Real-world datasets

`tests/realworld_conformance.py` checks public datasets whose publishers release the same data in several serializations: Schema.org, Wikidata entities, and W3C namespace documents. It parses every file, then compares each one with the first file in its dataset, so the publisher's other formats serve as the expected output.

```sh
python3 tests/realworld_conformance.py --binary ./semantic
python3 tests/realworld_conformance.py --binary ./semantic --offline --only wikidata-Q42
```

`tests/realworld_datasets.json` pins each download to a URL and SHA-256. Files are cached in `~/.cache/semantic/realworld` (or `--cache DIR`). If a hash no longer matches, the upstream file has changed, and its pin needs reviewing.

The runner also checks two pinned SPARQL queries: the ancestors of `schema:Person` in Schema.org and the five most frequent predicates on Wikidata's Douglas Adams entity (`Q42`). Each query runs directly on the publisher's N-Triples, Turtle, and JSON-LD, and must match the same expected SPARQL JSON, including row order and datatypes. Schema.org's N-Quads file still participates in the conversion check; it puts the vocabulary in a named graph rather than the default graph used by the query.

Each dataset entry can adjust the comparison for known publisher differences:

- `graph`: the file holds the dataset's triples in this one named graph. Schema.org's N-Quads release does this.
- `double_digits`: compare `xsd:double` values rounded to this many significant digits. Wikidata's Turtle and N-Triples write coordinates with 14 digits, but its JSON-LD writes full precision.
- `known_mismatch`: files that genuinely differ from the reference, with a reason. The run fails if such a file starts to match, so the entry can be removed.
