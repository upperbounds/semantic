# SPARQL reference

`semantic query` evaluates read-only queries over local files, and [`semantic update`](#updates) shows what a SPARQL update would change. For everyday use, start with the [README](../README.md).

Add [`--rdfs`](inference.md#rdfs) to query asserted and inferred triples together
in a single graph. An optional `--schema FILE` supplies the RDF schema.

## Supported features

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
- Extensions to SPARQL 1.1 for dates: `YEAR`, `MONTH`, `DAY`, `TZ`, and `TIMEZONE` of an `xsd:date`; adding a duration to an `xsd:date` or `xsd:dateTime`, or subtracting one; and subtracting two dates or two `dateTime` values
- `CONCAT`, `CONTAINS`, `STRSTARTS`, `STRENDS`, `STRLEN`, `SUBSTR`, `UCASE`, `LCASE`, `STRBEFORE`, and `STRAFTER` for strings and language-tagged literals
- `REGEX` and `REPLACE` for pattern matching and substitution
- Numeric `+`, `-`, `*`, and `/`, including unary signs, and `ABS`, `CEIL`, `FLOOR`, and `ROUND`
- `GROUP BY` variable and computed keys, `COUNT`, `SUM`, `AVG`, `MIN`, `MAX`, `GROUP_CONCAT`, and `SAMPLE`, and group filters with `HAVING`
- `ORDER BY` with multiple keys, `ASC`/`DESC`, and basic expressions
- `LIMIT` and `OFFSET` in either order
- Turtle-style abbreviations such as `a`, `;`, and `,`

In a folder with a [project file](cli.md#project-files), leave out the data files: `./semantic query overdue.rq`.

## Prefixes, base IRIs, and warnings

A query can use any prefix its data files declare, including prefixes in a JSON-LD document's outermost inline context. The query's own `PREFIX` declarations take precedence. If the data files give one prefix different meanings, the query must declare it. N-Triples and N-Quads have no prefixes to supply. Declare every prefix in queries you want to run in other SPARQL tools.

Relative IRIs in a query file resolve against that file's own IRI. In `-e` text they resolve against the base of the data file, or against nothing when there are several. A `BASE` declaration overrides both. `--base IRI` sets the starting base for the data and the query.

`semantic query` warns on standard error about mistakes that would otherwise just return empty results:

- a variable that nothing in the query binds, with a suggestion when a similar name exists
- a query over the default graph when all the data is in named graphs
- a relative IRI in a query file with no `BASE` or `--base`
- a calculation that fails, such as `MONTH(?due)` when `?due` is the text `"soon"`

SPARQL leaves the result of a failed calculation empty, which looks the same as missing data. `semantic query` prints one warning for each calculation in `SELECT`, `BIND`, or `GROUP BY` that fails, and for each aggregate such as `SUM`. It counts the rows or groups affected, and shows the values from the first failed row:

```text
<query>: warning: MONTH(?due) gave no value in 2 rows; in the first, ?due is "soon"
```

There is no warning when a variable in the calculation has no value, as after `OPTIONAL`, or when `COALESCE` or `IF` deals with the failure. Failures in `FILTER`, `HAVING`, and `ORDER BY` are not reported, and neither are any with `--explain`.

Add `--check-terms` to also be warned about classes and properties that the query or data uses but no loaded file defines, which catches most misspellings:

```console
$ ./semantic query ontology.ttl books.ttl -e 'SELECT ?b { ?b <urn:x:titel> ?t }' --check-terms
warning: property <urn:x:titel> is not defined, but used once in the query; did you mean <urn:x:title>?
?b
```

It checks predicates, properties inside paths, and the classes that `rdf:type`, `rdfs:subClassOf`, or a path such as `a/rdfs:subClassOf*` leads to. It covers every pattern, including those inside `EXISTS` and subqueries, but not a `CONSTRUCT` template. A term is only reported if the loaded files define another class, or another property, in the same namespace: everything up to the last `#` in the IRI, or else the last `/`, or else the last `:`. A vocabulary that you use without loading it therefore causes no warnings. [Undefined classes and properties](validation.md#undefined-classes-and-properties) lists what counts as a definition.

Warnings do not change the results or the exit status. `--quiet` hides them.

## Query speed

You can write triple patterns and property paths in any order. `semantic` starts with the ones it expects to need the least work, judging by the data, and keeps your order when there is little difference. When both ends of a path are known, it also chooses which end to start from.

Patterns do not move past `OPTIONAL`, `MINUS`, `BIND`, `UNION`, `VALUES`, or nested groups, and patterns inside `EXISTS` keep your order. If a query with one of these is slow, try moving its most selective patterns to the start.

Without `ORDER BY`, the order of rows can depend on the data, and with `LIMIT`, so can the choice of rows. The same query over the same data always gives the same result.

### Finding out why a query is slow

`--explain` runs the query and prints what each step did, instead of the results:

```console
$ ./semantic query examples/people.ttl --explain -e 'SELECT ?name { ?person foaf:name ?name FILTER(STRLEN(?name) > 3) } LIMIT 1'
Step                        Checked  Rows  Time (ms)  Notes
?person foaf:name ?name           1     1      0.014  stopped early
FILTER (STRLEN(?name) > 3)        0     1      0.050
SELECT, LIMIT 1                   0     1      0.001

Indexing and planning took 0.070 ms, and running took 0.115 ms.
```

Steps are listed in the order they ran, which can differ from the order you wrote. Groups such as `OPTIONAL` come before the steps inside them.

- **Checked** counts the triples or path edges the step looked at. For `OPTIONAL`, `MINUS`, `UNION`, `VALUES`, `GRAPH`, and nested groups, it counts the pairs of rows compared.
- **Rows** counts what the step produced, over all the times it ran.
- **Time** leaves out the steps inside a group, which have their own times. Measuring adds to it, so use it to compare steps.
- **Notes** point out a pattern that read every triple, a path that started from every node, and steps that stopped early or did not run.

The work of an `EXISTS` counts toward the filter that contains it. Reading the data files and applying `--rdfs` are not part of the report.

## Query output

By default, `SELECT` prints an aligned table in a terminal and TSV when its output is piped or redirected. `ASK` prints `true` or `false`, and `CONSTRUCT` and `DESCRIBE` write Turtle using the prefixes of the query and its data.

Tables are for reading: they shorten IRIs with the available prefixes and end with a row count. Use `--format table` to request one explicitly, and another format for anything a program will read.

Use `--format json` for W3C SPARQL Results JSON from `SELECT` or `ASK`. JSON preserves RDF term kinds, lexical forms, datatypes, and language tags. Unbound variables are omitted from each row; a bound empty string is still present.

Use `--format xml` for W3C SPARQL Results XML (`.srx`) from `SELECT` or `ASK`. It preserves the same RDF term details as JSON. If a result contains a character XML 1.0 cannot represent, the command reports the code point and writes no partial document. Use JSON to preserve those values.

Use `--format csv` for `SELECT` results with an unprefixed header and CRLF record endings. CSV uses bare IRIs and literal text, drops datatype and language information, and represents both unbound variables and empty strings as empty fields. `--format tsv` selects TSV even in a terminal. For graph queries, omit `--format`.

## Updates

`semantic update` applies a SPARQL update in memory and prints the changed data as TriG. It never changes your files:

```console
$ ./semantic update examples/people.ttl -e 'DELETE { ?p foaf:name ?n } INSERT { ?p ex:alias ?n } WHERE { ?p foaf:name ?n }' > changed.trig
added 3 triples, removed 3 triples
```

To keep the result, save it to a new file. Do not redirect the output to an input file, because the shell empties that file first. Comments and layout are not kept.

- **Supported:** `INSERT DATA`, `DELETE DATA`, `DELETE WHERE`, `DELETE` and `INSERT` with `WHERE`, `WITH`, `USING`, `CLEAR`, `DROP`, `CREATE`, `COPY`, `MOVE`, and `ADD`. `LOAD` is not, because it would read other files or URLs; list those files as data instead.
- **Several operations:** separate them with `;`. Each one sees the changes made by those before it. If any fails, nothing is printed except the error.
- **Missing graphs:** `CLEAR`, `DROP`, `COPY`, `MOVE`, and `ADD` fail if the graph they read or clear does not exist, and `CREATE` fails if it does. With `SILENT`, that operation changes nothing instead. `USING` always needs a graph that exists.
- **Empty graphs:** removing the last triple from a named graph leaves an empty graph. Use `DROP` to remove the graph itself.
- **Blank nodes:** one in `INSERT` or `INSERT DATA` is always a new node. To delete triples that have blank nodes, match them with variables.
- **Skipped triples:** when a match leaves a variable unbound, or puts a literal where RDF does not allow one, that triple is left out. `update` warns about a variable that nothing can bind.
- **Counts:** these add up the changes of every operation. Replacing a triple with itself does not count.

## Writing queries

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

`ORDER BY` puts unbound values first, then blank nodes, IRIs, numbers, plain strings, language-tagged text, booleans, `dateTime` values, dates, times, and all other literals. Language-tagged text sorts by its text and then by its tag, ignoring the tag's case. SPARQL leaves the order of different literal types open, so other tools may differ.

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

`BIND(IRI(ENCODE_FOR_URI(?name)) AS ?id)` turns a name into an IRI under the query's `BASE`. Without a `BASE`, the rules in [Prefixes, base IRIs, and warnings](#prefixes-base-iris-and-warnings) choose the base. `ENCODE_FOR_URI` percent-encodes the UTF-8 bytes of reserved and non-ASCII characters; use it on individual components. `IRI` resolves a reference without fetching it.

`STRLANG(?label, "en")` adds a language tag. `STRDT(?text, xsd:integer)` adds a datatype while preserving the original text, even if it is invalid for that datatype. Use `xsd:integer(?text)` when you want validation and conversion.

`BNODE()` creates a fresh blank node on each invocation. `BNODE("address")` gives the same node when called repeatedly with that string in one solution, and a different node in each other solution, even for duplicate rows. Generated nodes are distinct from dataset and `CONSTRUCT` template blank nodes.

`UUID()` generates a version 4 `urn:uuid:` IRI, and `STRUUID()` generates a version 4 UUID as an `xsd:string` without the prefix. Each call generates a new UUID. `RAND()` draws an `xsd:double` in `[0, 1)` on every call; for example, `FILTER(RAND() < 0.1)` samples about 10% of solutions.

With the `xsd:` prefix declared, use `BIND(xsd:integer(?text) AS ?number)` to convert imported text. Invalid lexical forms and incompatible types raise expression errors, so `COALESCE(xsd:integer(?text), 0)` can supply a fallback. Casting a numeric value to `xsd:integer` truncates toward zero. Casting the string `"2.5"` to `xsd:integer` raises an error; cast it to `xsd:decimal` first to truncate it.

`xsd:dateTime("2024-03-01T00:00:00+02:00")` creates a date-time literal. Comparisons and `ORDER BY` honor timezone offsets for `xsd:dateTime`, `xsd:date`, and `xsd:time` values of the same datatype. The implicit timezone is UTC, and fractional seconds are compared without rounding. Calendar years use XML Schema 1.0 numbering and support up to 16 year digits.

Date/time extractors take an `xsd:dateTime` and use its local components. `YEAR`, `MONTH`, `DAY`, `TZ`, and `TIMEZONE` also take an `xsd:date`. For example, `GROUP BY (MONTH(?stamp) AS ?month)` groups by local month, and `SECONDS(?stamp)` returns an exact decimal. `TZ` returns the timezone suffix (or `""` if absent); `TIMEZONE` returns an `xsd:dayTimeDuration` and raises an expression error if the offset is absent. `NOW()` returns the same UTC timestamp throughout one query execution, including subqueries.

`?date + "P14D"^^xsd:duration` gives the date two weeks later. The other operand can be an `xsd:duration`, `xsd:dayTimeDuration`, or `xsd:yearMonthDuration`, and the result keeps the datatype and timezone of the date. Months are added first, and the day moves back to the end of a shorter month: January 31 plus `P1M` is February 28 or 29. Days and time are added after that. An `xsd:date` counts from midnight and the result drops the time of day, so subtracting `PT1H` gives the day before.

`?end - ?start` gives an `xsd:dayTimeDuration` such as `P14D`, `-P1DT2H`, or `PT0S`. Both values must be `xsd:date`, or both `xsd:dateTime`. As in comparisons, a value without a timezone is in UTC. A malformed duration, or a result outside the supported years, is an expression error.

Durations themselves can't be compared with `<` or `>`, or sorted by length. To find gaps longer than two weeks, compare dates: `FILTER(?end > ?start + "P14D"^^xsd:duration)`. Other SPARQL tools may not support any of this date arithmetic.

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

The conformance runner covers local query evaluation and selected syntax cases. It also runs the W3C update tests. `SERVICE`, `LOAD`, arbitrary IRI-named extension functions, and the SPARQL hash functions are unsupported. Supply the dataset as local files or standard input. Positive syntax fixtures with `FROM` may require graphs absent from the fixture's dataset; the CLI checks that those graphs exist as part of evaluation.
