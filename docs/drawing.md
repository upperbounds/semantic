# Drawings

`semantic draw` shows how the resources in a file are linked:

```sh
./semantic draw examples/people.ttl > people.svg
```

<img src="assets/people.svg" alt="Alice knows Bob and Carol. Each box lists the resource's class, name, and age." width="430">

- **Boxes** are resources, titled with their `rdfs:label` or their name. Rounded boxes titled `[ ]` are blank nodes.
- **Text in a box** lists its classes (after `a`), its literal values, and its links to resources that are not drawn. Long text and long lists are cut, and say so with `…`.
- **Arrows** are links. Several links from one resource to another share an arrow.
- **Colors** stand for classes. If a resource has several, the one most common in the drawing decides. The first eight get a color.
- **Frames** are named graphs, around resources that only that graph describes.

## Views

| View | Shows |
| --- | --- |
| `--view data` | Resources and their links. This is the default |
| `--view schema` | One box for each class, with the number of resources, and of triples for each property and link |

The schema view is taken from the data, so it needs no ontology, and it stays small however many resources there are. Start with it to get to know a large file. A resource with several classes counts for each of them.

## Choosing what to draw

A drawing is hard to read beyond about 50 boxes, so `draw` refuses to draw more and tells you how many there are. Raise that with `--limit N`, or choose a part of the graph:

| Option | Draws |
| --- | --- |
| `--around TERM` | One resource and those linked to it, in either direction. Add `--depth N` to follow more links |
| `--class TERM` | Only resources of this class |
| `--only TERM` | Only this predicate. Classes and labels are still shown |
| `--hide TERM` | Everything except this predicate |

A term is a name with a prefix from the data, such as `ex:alice`, or a full IRI. The prefixes `rdf`, `rdfs`, `owl`, and `xsd` always work. Repeat `--class`, `--only`, or `--hide` to name several, and combine options to narrow further:

```sh
./semantic draw model.ttl --only rdfs:subClassOf > classes.svg
./semantic draw people.ttl --around ex:alice --depth 2 --hide foaf:age > alice.svg
```

For anything else, draw the result of a query:

```sh
./semantic query people.ttl -e 'CONSTRUCT WHERE { ?a foaf:knows ?b }' | ./semantic draw - --from turtle > knows.svg
```

With `--rdfs`, the drawing includes [inferred facts](inference.md).

## Output formats

| Format | Use |
| --- | --- |
| `--to svg` | Opens in any browser. This is the default |
| `--to mermaid` | Text to paste into a `mermaid` code block, which GitHub and many Markdown tools draw |
| `--to dot` | Text for [Graphviz](https://graphviz.org), which has more layouts and copes with larger graphs |

SVG has a fixed maximum size: about 1,500 boxes and 4,000 arrows, or fewer if many arrows are long. For more, use `--to dot`.

The same data always gives the same drawing, so you can commit drawings and compare them.
