# semantic

An experimental RDF and Notation3 toolkit written in [Blood](https://github.com/anomalyco/blood). It provides both a command-line program and reusable Blood modules for parsing, serializing, merging, comparing, querying, and reasoning over semantic-web data.

## Features

- **RDF data model:** triples, literals, blank nodes, default graphs, and named graphs.
- **RDF formats:** N-Triples, N-Quads, Turtle, TriG, and expanded JSON-LD.
- **Notation3:** parsing and serialization of formulas, collections, quick variables, path expressions, and implications.
- **Dataset operations:** merge independent blank-node scopes, remove duplicate quads, and compare datasets up to blank-node isomorphism.
- **SPARQL:** run read-only queries over local RDF datasets and export results as TSV, JSON, CSV, XML, or Turtle, depending on the query form.
- **Forward inference:** derive facts from range-restricted N3 rules, with optional derivation explanations.
- **Conformance tooling:** runners for pinned W3C N3 syntax, JSON-LD `toRdf`, and SPARQL suites.

## Requirements

- A [Blood toolchain](https://github.com/anomalyco/blood) and its native build prerequisites, including Clang 16 or newer.
- Python 3 and Git for the optional W3C conformance runners. They also need network access unless given local suite checkouts.

Blood is pre-alpha and does not promise backward compatibility before 1.0; a different compiler version may require source changes.

## Build

```sh
blood build semantic.main -o semantic
./semantic --help
```

The package has no external Blood dependencies.

## Command-line usage

```text
semantic validate [--base IRI] FILE
semantic convert --to FORMAT [--base IRI] FILE
semantic merge --to FORMAT FILE [FILE ...]
semantic compare LEFT RIGHT
semantic infer [--explain] [--base IRI] FILE.n3
semantic query [--format tsv|json|csv|xml] DATASET QUERY.rq
```

For example:

```sh
# Check that a document parses.
./semantic validate data.ttl

# Convert a dataset, preserving its named graphs.
./semantic convert --to nquads data.trig > data.nq

# Merge files without accidentally identifying their blank nodes.
./semantic merge --to trig first.ttl second.ttl > merged.trig

# Compare datasets as RDF, ignoring blank-node labels.
./semantic compare expected.nq actual.nq

# Evaluate a local SPARQL SELECT query.
./semantic query data.trig query.rq
./semantic query --format json data.trig query.rq
./semantic query --format xml data.trig query.rq > results.srx

# Print only newly derived N3 facts, or explain their derivations.
./semantic infer rules.n3
./semantic infer --explain rules.n3
```

### Formats

Input format is selected by filename extension:

| Extension | Input format |
| --- | --- |
| `.ttl` | Turtle |
| `.trig` | TriG |
| `.jsonld` | JSON-LD |
| `.n3` | Notation3 |
| `.nq` | N-Quads |
| Anything else | N-Triples |

Output formats accepted by `--to` are `turtle` (or `ttl`), `trig`, `jsonld`, `n3`, `nquads`, and `ntriples`. Serializers emit expanded forms with explicit identifiers and datatypes rather than choosing prefixes or compacting output.

Turtle, TriG, JSON-LD, and N3 inputs use the file's IRI as their default base. Pass `--base IRI` to override it. Other input formats do not accept `--base`.

Named graphs can be written as TriG, JSON-LD, or N-Quads. Conversion to Turtle, N-Triples, or N3 is rejected when the dataset contains named graphs. N-Quads also cannot represent an empty named graph.

`compare` prints `equal` or `different`. Its exit status is `0` for equal datasets, `1` for different datasets, and `2` on an error.

## SPARQL support

The query engine supports:

- `SELECT` with variables, computed columns `(expression AS ?alias)`, or `*`
- `ASK` for a boolean answer
- `CONSTRUCT { ... } WHERE { ... }` and the `CONSTRUCT WHERE { ... }` shorthand to write a new RDF graph as Turtle
- `DESCRIBE` to inspect IRIs or resources selected by query variables, returning Turtle
- Nested `SELECT` queries, with their own projection, sorting, and pagination
- `DISTINCT` and `REDUCED`
- `PREFIX` and `BASE` declarations
- Basic graph patterns and joins
- Named `GRAPH` groups and graph-name variables
- `FROM` and `FROM NAMED` to select graphs from the supplied dataset
- Property paths: sequences (`/`), alternatives (`|`), inverses (`^`), negated property sets (`!`), and repetition (`?`, `*`, `+`)
- `UNION` for alternative graph patterns
- `VALUES` for inline or trailing tables, including `UNDEF` cells
- `BIND(expression AS ?variable)` using the same expressions as `FILTER`
- `OPTIONAL` groups and group-scoped `FILTER` expressions
- `EXISTS` and `NOT EXISTS` tests correlated with the current solution and graph
- `MINUS` to subtract compatible solutions that share at least one bound variable
- `BOUND`, `DATATYPE`, `LANG`, `LANGMATCHES`, `STR`, `COALESCE`, `IF`, `=`, `!=`, `<`, `<=`, `>`, `>=`, `!`, `&&`, and `||` in expressions
- `IN`, `NOT IN`, `sameTerm`, `isIRI` (also `isURI`), `isBlank`, `isLiteral`, and `isNumeric`
- `IRI` (also `URI`), `ENCODE_FOR_URI`, `STRLANG`, and `STRDT` for constructing RDF terms
- `BNODE()` and `BNODE(label)` for constructing blank nodes
- `UUID()`, `STRUUID()`, and `RAND()`
- XSD casts to `string`, `boolean`, `integer`, `decimal`, `float`, `double`, and `dateTime`
- `YEAR`, `MONTH`, `DAY`, `HOURS`, `MINUTES`, `SECONDS`, `TZ`, `TIMEZONE`, and `NOW`
- `CONCAT`, `CONTAINS`, `STRSTARTS`, `STRENDS`, `STRLEN`, `SUBSTR`, `UCASE`, `LCASE`, `STRBEFORE`, and `STRAFTER` for strings and language-tagged literals
- `REGEX` and `REPLACE` for pattern matching and substitution
- Numeric `+`, `-`, `*`, and `/`, including unary signs, and `ABS`, `CEIL`, `FLOOR`, and `ROUND`
- `GROUP BY` variable and computed keys, `COUNT`, `SUM`, `AVG`, `MIN`, `MAX`, `GROUP_CONCAT`, and `SAMPLE`, and group filters with `HAVING`
- `ORDER BY` with multiple keys, `ASC`/`DESC`, and basic expressions
- `LIMIT` and `OFFSET` in either order
- Turtle-style abbreviations such as `a`, `;`, and `,`

### Query output

By default, `SELECT` writes TSV, `ASK` prints `true` or `false`, and `CONSTRUCT` and `DESCRIBE` write Turtle.

Use `--format json` for W3C SPARQL Results JSON from `SELECT` or `ASK`. JSON preserves RDF term kinds, lexical forms, datatypes, and language tags. Unbound variables are omitted from each row; a bound empty string is still present.

Use `--format xml` for W3C SPARQL Results XML (`.srx`) from `SELECT` or `ASK`. It preserves the same RDF term details as JSON. If a result contains a character XML 1.0 cannot represent, the command reports the code point and writes no partial document. Use JSON to preserve those values.

Use `--format csv` for `SELECT` results with an unprefixed header and CRLF record endings. CSV uses bare IRIs and literal text, drops datatype and language information, and represents both unbound variables and empty strings as empty fields. `--format tsv` explicitly selects the default `SELECT` format. For graph queries, omit `--format`.

For example:

```sparql
PREFIX ex: <https://example.com/>

SELECT ?name ?email WHERE {
  ?person ex:name ?name .
  OPTIONAL { ?person ex:email ?email . }
  FILTER (?name != "")
}
ORDER BY ?name ?email
LIMIT 20
```

Sort keys can use variables that aren't projected. `DISTINCT` is applied before pagination. Include an `ORDER BY` with enough keys to break ties when you need repeatable pages.

`REDUCED` permits duplicate removal; `semantic` currently retains all duplicates. Use `DISTINCT` to guarantee unique rows.

A nested `SELECT` runs independently in the active graph. It applies its own `ORDER BY`, `LIMIT`, and `OFFSET` before joining with the surrounding patterns. Only its projected variables participate in the join.

To create a graph with selected or renamed predicates, use an explicit `CONSTRUCT` template:

```sparql
PREFIX ex: <https://example.com/>
CONSTRUCT { ?person ex:contactName ?name }
WHERE { ?person ex:name ?name }
```

`semantic query data.ttl contacts.rq > contacts.ttl` writes the result without changing the input. The template is applied after any sorting and pagination. Duplicate triples collapse into one, triples with unbound or invalid terms are skipped, and template blank nodes are fresh for each solution.

When the template and match are the same basic triple pattern, use `CONSTRUCT WHERE { ?person ex:name ?name }`. Filters, property paths, and other graph patterns require the explicit form.

`DESCRIBE <https://example.com/alice>` returns outgoing triples for Alice from the default graph. It follows blank-node objects recursively, visits each resource once, and emits each triple once. It does not follow IRI objects or include incoming triples.

Use `DESCRIBE ?person WHERE { ... }` to describe selected resources, or `DESCRIBE *` to use all in-scope variables. Literals and unbound variables are ignored. `WHERE` can select targets from named graphs; the description itself still comes from the query's default graph. Sorting and pagination apply to solutions that supply variable targets. Explicit IRIs are included even when there are no solutions on the selected page.

`FROM <iri>` merges the named graph identified by that IRI into the query's default graph. `FROM NAMED <iri>` makes the named graph available to `GRAPH`, even if it is empty. These clauses replace the query dataset: `FROM NAMED` alone leaves the default graph empty, and `FROM` alone exposes no named graphs. Repeated clauses selecting the same graph for the same role have no additional effect, and blank nodes in different `FROM` graphs are kept separate.

Graph IRIs must already exist in the supplied dataset. An unknown IRI is an error; no graph is fetched from the network or loaded from another file.

Use `SELECT (?price / ?quantity AS ?unitPrice)` to compute a column. `SELECT` expressions can reuse an earlier alias in the same clause. A failed expression leaves its column blank and keeps the row. Aliases are assigned after `HAVING` and trailing `VALUES`, so `ORDER BY` can use them. Grouped expressions can combine aggregates, grouping keys, earlier aliases, and variables from trailing `VALUES`. `DATATYPE(?value)` returns a literal's datatype IRI, including `rdf:langString` for a language-tagged string.

`COALESCE(?label, "(unlabeled)")` returns the first argument that evaluates successfully. `IF(?price > 10, "high", "low")` evaluates only the selected branch. An error in the `IF` condition propagates; `COALESCE` returns an error when no argument succeeds.

`?status IN ("open", "pending")` tests membership using `=`. A match takes precedence over errors from other list entries. `sameTerm` compares exact RDF terms, so `"01"^^xsd:integer` and `1` are different terms even though they compare equal with `=`. `isNumeric` checks both the numeric datatype and the validity of the literal's value, including ranges for derived integer types.

`BIND(IRI(ENCODE_FOR_URI(?name)) AS ?id)` turns a name into an IRI under the query's `BASE`. By default the CLI uses the query file's IRI as the base. `ENCODE_FOR_URI` percent-encodes the UTF-8 bytes of reserved and non-ASCII characters; use it on individual components. `IRI` resolves a reference without fetching it.

`STRLANG(?label, "en")` adds a language tag. `STRDT(?text, xsd:integer)` adds a datatype while preserving the original text, even if it is invalid for that datatype. Use `xsd:integer(?text)` when you want validation and conversion.

`BNODE()` creates a fresh blank node on each invocation. `BNODE("address")` gives the same node when called repeatedly with that string in one solution, and a different node in each other solution, even for duplicate rows. Generated nodes are distinct from dataset and `CONSTRUCT` template blank nodes.

`UUID()` generates a version 4 `urn:uuid:` IRI, and `STRUUID()` generates a version 4 UUID as an `xsd:string` without the prefix. Each call generates a new UUID. `RAND()` draws an `xsd:double` in `[0, 1)` on every call; for example, `FILTER(RAND() < 0.1)` samples about 10% of solutions.

With the `xsd:` prefix declared, use `BIND(xsd:integer(?text) AS ?number)` to convert imported text. Invalid lexical forms and incompatible types raise expression errors, so `COALESCE(xsd:integer(?text), 0)` can supply a fallback. Casting a numeric value to `xsd:integer` truncates toward zero. Casting the string `"2.5"` to `xsd:integer` raises an error; cast it to `xsd:decimal` first to truncate it.

`xsd:dateTime("2024-03-01T00:00:00+02:00")` creates a date-time literal. Comparisons and `ORDER BY` honor timezone offsets for `xsd:dateTime`, `xsd:date`, and `xsd:time` values of the same datatype. The implicit timezone is UTC, and fractional seconds are compared without rounding. Calendar years use XML Schema 1.0 numbering and support up to 16 year digits.

Date/time extractors take an `xsd:dateTime` and use its local components. For example, `GROUP BY (MONTH(?stamp) AS ?month)` groups by local month, and `SECONDS(?stamp)` returns an exact decimal. `TZ` returns the timezone suffix (or `""` if absent); `TIMEZONE` returns an `xsd:dayTimeDuration` and raises an expression error if the offset is absent. `NOW()` returns the same UTC timestamp throughout one query execution, including subqueries.

Use `FILTER LANGMATCHES(LANG(?label), "en")` to match `en` and its regional variants, and `STR(?label)` to extract the literal's text. Use `FILTER NOT EXISTS { ?person ex:email ?email }` to find people without an email. A path such as `?person ex:knows+ ?contact` follows one or more edges in the active graph and returns each reachable endpoint once per starting node.

Use `CONCAT(?first, " ", ?last)` to build a full name, or `FILTER CONTAINS(?label, "cat")` to match text. The string tests are case-sensitive. `STRLEN` counts Unicode code points, and `CONCAT` keeps a language tag when all arguments share that tag.

`SUBSTR(?label, 2, 3)` takes up to three Unicode code points starting at position two. `UCASE` and `LCASE` apply Unicode case conversion. `STRBEFORE` and `STRAFTER` split at the first occurrence of a compatible search string. These functions preserve the source language tag, except that a failed search returns an untagged empty string.

`ABS`, `CEIL`, `FLOOR`, and `ROUND` preserve the numeric type (`integer`, `decimal`, `float`, or `double`). `ROUND` breaks ties toward positive infinity, so `ROUND(-2.5)` is `-2.0`. Integer and decimal results remain exact.

Use `FILTER REGEX(?label, "^cat", "i")` for case-insensitive matching, or `REPLACE(?label, " +", "-")` to replace each run of spaces. Both accept `i` (case-insensitive), `m` (multiline anchors), `s` (dot matches line breaks), `x` (ignore whitespace outside character classes), and `q` (literal pattern and replacement).

In replacements, `$0` inserts the whole match and `$1`, `$2`, and so on insert captured groups. `REPLACE` preserves an input language tag and rejects patterns that match the empty string. The regex implementation supports a subset of XPath syntax; pattern backreferences, Unicode block names, and Unicode property escapes inside case-insensitive character classes are unsupported.

`?person a ex:Subscriber MINUS { ?person ex:status ex:Cancelled }` excludes cancelled subscribers. `MINUS` evaluates its right-hand group independently. It removes a solution only if the two sides share a bound variable and agree on every variable bound on both sides.

To match alternatives, use `{ ?person ex:email ?contact } UNION { ?person ex:username ?contact }`. Filters inside a branch apply only to that branch. If two branches produce the same row, both rows are returned unless you use `DISTINCT`.

Use `VALUES ?person { ex:alice ex:bob }` for a single column, or `VALUES (?person ?email) { (ex:alice UNDEF) (ex:bob <mailto:bob@example.com>) }` for tuples. `UNDEF` leaves a variable unbound in that row and doesn't overwrite an existing binding. A trailing `VALUES` clause joins with the results of `WHERE` before sorting, deduplication, and pagination.

`BIND(?price * ?quantity AS ?total)` names a value for later patterns, filters, or output columns. The target must be new at that point in the current group. If the expression fails, the row remains and the target is unbound.

To find RDF classes with more than one resource:

```sparql
SELECT ?class (COUNT(DISTINCT ?resource) AS ?total) WHERE {
  ?resource a ?class .
}
GROUP BY ?class
HAVING (COUNT(DISTINCT ?resource) > 1)
ORDER BY DESC(?total) ?class
```

`COUNT(*)` counts rows, while `COUNT(expression)` counts successful results and skips unbound values and expression errors. `DISTINCT` inside `COUNT` deduplicates the resulting RDF terms or, for `COUNT(DISTINCT *)`, full solution mappings. Without `GROUP BY`, a count over no matches returns zero; with explicit groups, no matches produce no rows.

Use `GROUP BY (DATATYPE(?value) AS ?type)` to group by datatype. A key alias is available to later keys, aggregate arguments, `HAVING`, and `SELECT`. If a key expression fails, the row joins the group with that key unbound. An expression without `AS` still groups rows, but introduces no output variable.

`SUM(?price * ?quantity)` adds the numeric results of an expression. `SUM(DISTINCT ...)` deduplicates those results before adding them. `SUM` returns integer zero for an empty implicit group. An unbound, nonnumeric, or erroneous input leaves the sum unbound for that group.

`AVG(expression)` divides the sum by the number of values. `AVG(DISTINCT ...)` deduplicates before both summing and counting. If the argument has no bound, non-error values, the average is integer zero. Otherwise, a summation error leaves the average unbound.

`MIN(expression)` and `MAX(expression)` select a term using the same comparisons as `ORDER BY`, preserving its datatype and lexical form. Both accept `DISTINCT`. An empty implicit group or an argument error leaves the result unbound.

`GROUP_CONCAT(DISTINCT ?label; SEPARATOR=", ")` joins strings in a group with a custom separator. The default separator is one space, and the result is always an untagged string. An empty implicit group returns `""`; an unbound or non-string input leaves the result unbound. Use `STR` to convert other literals or IRIs to strings. The concatenation order is unspecified.

`SAMPLE(expression)` returns one successful result from each group, preserving the RDF term. It accepts `DISTINCT` and leaves the result unbound when no argument evaluates successfully. Which value it picks is unspecified.

`HAVING` can use aggregates and the same expression operators as `FILTER`. All conditions must pass. `HAVING` runs before trailing `VALUES` and before `SELECT` aliases are bound, so write `HAVING (COUNT(*) > 1)` rather than `HAVING (?total > 1)` when `?total` is a `SELECT` alias. Grouped queries use explicit projections, and their sort keys can use grouping variables, aggregates, aggregate aliases, and trailing `VALUES` variables.

Value comparisons support strings, booleans, temporal literals as described above, and `xsd:integer`, `xsd:decimal`, `xsd:float`, and `xsd:double`. Derived integer types such as `xsd:short` and `xsd:unsignedLong` participate in numeric operations after their ranges are checked. Integer and decimal arithmetic is exact except for repeating quotients, which round to 34 significant digits, ties to even. Integer division returns a decimal. Dividing integers or decimals by zero is an expression error; floating-point division follows IEEE rules.

The conformance runner covers local query evaluation and selected syntax cases. `SERVICE`, updates, arbitrary IRI-named extension functions, and the SPARQL hash functions are unsupported. Supply the dataset as a local file. Positive syntax fixtures with `FROM` may require graphs absent from the fixture's dataset; the CLI checks that those graphs exist as part of evaluation.

## N3 inference

Inference handles forward `=>` rules whose conclusion variables all occur in their premises. It performs semi-naive forward chaining and uses only terms already present in the document.

```n3
@prefix : <urn:ex:> .

:alice a :Person .
{ ?x a :Person } => { ?x a :Agent } .
```

Running `semantic infer` prints newly derived facts without repeating asserted input. Running it with `--explain` also reports the rules, asserted premises, inferred premises, and variable bindings used for the first derivation found for each fact.

Inference does not currently evaluate N3 built-ins, nested or backward rules, collections, quoted facts, or fresh blank nodes in conclusions.

## Library layout

The CLI is a thin wrapper around modules that can also be used directly from Blood:

| File | Purpose |
| --- | --- |
| `rdf.blood` | RDF triple and dataset types |
| `iri.blood` | Absolute-IRI checks and reference resolution |
| `ntriples.blood`, `nquads.blood` | Line-oriented RDF parsing and serialization |
| `turtle.blood`, `trig.blood` | Turtle-family reader and dataset serialization |
| `jsonld.blood`, `jsonld_context.blood` | JSON-LD expansion, contexts, and expanded output |
| `n3.blood` | N3 document model, parser, serializer, and RDF projection |
| `merge.blood`, `compare.blood` | Dataset merging and blank-node-aware comparison |
| `sparql*.blood`, `matching.blood` | SPARQL parsing, graph matching, filtering, ordering, and result formats |
| `reasoner.blood` | Forward N3 inference and explanations |
| `main.blood` | Command-line interface |

Use `blood map --docs` for public signatures and documentation, or `blood show --docs SYMBOL` for a particular definition.

## Development and tests

```sh
blood test
blood check
blood lint
```

Run the pinned W3C suites against a built executable:

```sh
python3 tests/n3_conformance.py --binary ./semantic
python3 tests/jsonld_conformance.py --binary ./semantic
python3 tests/sparql_conformance.py --binary ./semantic
```

Each runner fetches its pinned suite unless `--suite PATH` supplies a checkout at the required revision. The N3 and JSON-LD runners accept `--jobs N`. The SPARQL runner requires RDFLib 7.6 or later and accepts `--compare-rdflib` to also compare RDFLib's evaluator against the W3C results. These runners cover selected fixtures; see `tests/jsonld_cases.json` and `tests/sparql_cases.json`.

### SPARQL benchmark

```sh
blood build
python3 tests/sparql_benchmark.py
python3 tests/sparql_benchmark.py --sizes 1000 4000 10000 --repeats 5 --json > benchmark.json
```

The runner generates deterministic Turtle datasets at each size and verifies the complete TSV results for three workloads:

- **Selective join:** join two properties for the roughly 1 in 16 resources that match a marker.
- **Property path:** follow a transitive chain with shortcut edges from one bound starting node.
- **Grouped sort:** sum values in buckets and sort the totals, with ties broken by bucket IRI.

Measurements include starting the CLI, parsing the dataset and query, evaluating it, and writing TSV. Dataset generation, result verification, and the default one warmup per workload and size are excluded. The table reports median elapsed time and the largest peak RSS among measured runs; `--json` includes every sample. Use `--binary` to compare builds on the same machine, `--workload` to rerun a single query shape, and `--warmups` to change the warmup count. The runner needs Python 3.9+ and a C compiler (`CC` or `cc`) on Linux or macOS; it uses no network or third-party Python packages.

#### Initial baseline

Engine source `082116b`, built with `blood build` on an AMD Ryzen 7 255 running x86-64 Linux 7.3.9 (Blood 0.0.20, Python 3.14.10, GCC 16.2.1 for the timing helper). Each measurement used one warmup and three timed runs.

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

#### More path starts and small result pages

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

In separate paired runs, adding `LIMIT 10` to the 16-start path still took 70.66 ms and 72.88 MiB: the evaluator builds the intermediate path solutions before applying the limit. Removing `ORDER BY` from the grouped query with `LIMIT 10` changed median time from 354.24 to 349.54 ms, with essentially unchanged peak RSS. On this workload the full sort is a small share of end-to-end cost.

### Real-world datasets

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

## Current scope

The project is experimental. In particular, JSON-LD support is limited to expanded documents and a subset of JSON-LD 1.1 with inline contexts. Remote contexts and features including `@reverse`, `@nest`, `@direction`, protected contexts, and several container modes are not implemented. N3-to-RDF conversion rejects variables, quoted formulas, literal subjects, non-IRI predicates, and other constructs that have no RDF dataset representation.
