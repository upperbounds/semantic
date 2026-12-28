# Drawings

`semantic draw` shows how the resources in a file are linked:

```sh
./semantic draw examples/people.ttl > people.svg
```

<img src="assets/people.svg" alt="Alice knows Bob and Carol. Each box lists the resource's class, name, and age." width="409">

- **Boxes** are resources, titled with their `rdfs:label` or their name. Rounded boxes titled `[ ]` are blank nodes.
- **Text in a box** lists its classes (after `a`), its literal values, and its links to resources that are not drawn. Very long text and long lists are cut, and say so with `…`.
- **Names:** properties, classes, and resources show their `rdfs:label` if the data has one. Options still need the name or IRI.
- **Arrows** are links. Several links from one resource to another share an arrow.
- **Lists**, such as `( ex:a ex:b )` in Turtle, are drawn as links to their members. If the order means something, the arrows are numbered: `ex:steps [2]`. A list with literals, or with members that are not drawn, is also text in the box: `sh:in (small, large)`. A broken list, such as one without an end, is drawn as it is stored.
- **Colors** stand for classes. If a resource has several, the one most common in the drawing decides. A class keeps its color whatever part of the data you draw. There are eight colors, so with more classes than that, some share one; [choose your own](#colors) to prevent it.
- **Frames** are named graphs, around resources that only that graph describes.

## Views

| View | Shows |
| --- | --- |
| `--view data` | Resources and their links. This is the default |
| `--view schema` | One box for each class, with the number of resources, and of triples for each property and link |

The schema view is taken from the data, so it needs no ontology, and it stays small however many resources there are. Start with it to get to know a large file. A resource with several classes counts for each of them.

The schema view leaves out the classes of RDF, RDFS, and OWL, such as `owl:Class`, and resources without a class. It lists what it left out on standard error. Add `--all` to draw them.

## Choosing what to draw

A drawing is hard to read beyond about 50 boxes, so `draw` refuses to draw more and tells you how many there are. Raise that with `--limit N`, or choose a part of the graph:

| Option | Draws |
| --- | --- |
| `--around TERM` | One resource and those linked to it, in either direction. Add `--depth N` to follow more links |
| `--class TERM` | Only resources of this class |
| `--where TERM=VALUE` | Only resources with this value, [where it applies](#choosing-by-value) |
| `--only TERM` | Only this predicate. Classes and labels are still shown |
| `--hide TERM` | Everything except this predicate |

A term is a name with a prefix from the data, such as `ex:alice`, or a full IRI. The prefixes `rdf`, `rdfs`, `owl`, and `xsd` always work. Repeat `--class`, `--where`, `--only`, or `--hide` to name several, and combine options to narrow further. A name that appears nowhere in the data is an error, so that a typing mistake cannot draw the wrong thing:

```sh
./semantic draw model.ttl --only rdfs:subClassOf > classes.svg
./semantic draw people.ttl --around ex:alice --depth 2 --hide foaf:age > alice.svg
```

### Choosing by value

Data often describes several times or versions at once. `--where` draws one of them:

```sh
./semantic draw plan.ttl --where ex:phase=ex:Current > current.svg
```

This leaves out the resources whose `ex:phase` is something else, and the links to them. Resources without an `ex:phase` stay, because it may not apply to them. If you name a class with `--class` or `--edge`, and some of its members have an `ex:phase`, the members without one are left out too. A resource that you give as the value always stays, so `--where ex:partOf=ex:sales` draws the parts of Sales with arrows to Sales.

The value is a term, or the text of a literal, such as `ex:active=true`. Put a literal that contains a colon in double quotes: `'ex:start="10:30"'`. Repeat the option with the same predicate to allow several values. Conditions on different predicates must all be met, each where it applies.

### Resources that stand for links

Some resources describe a link rather than a thing: a flow from one system to another, or a job that a person has at a company. `--edge` draws them as arrows:

```sh
./semantic draw systems.ttl --class ex:System \
  --edge ex:DataFlow --edge-from ex:fromSystem --edge-to ex:toSystem --edge-label ex:carries > flows.svg
```

`--edge` names the class, and `--edge-from` and `--edge-to` the predicates that lead to the two ends. The arrow shows the values of `--edge-label`; without that, or without a value, it shows the resource's own label or name. Its other facts are not shown. A resource that lacks an end stays a box; a message says how many do. To leave those out, name the classes to draw with `--class`. If some lead to resources outside the drawing, the box at the other end says how many. To choose among them, use `--where`. `--only` and `--hide` do not affect these arrows. To draw nothing but these arrows between plain boxes, add `--only` with one of their own predicates, such as `--only ex:carries`.

### Any other choice

Draw the result of a query:

```sh
./semantic query people.ttl -e 'CONSTRUCT WHERE { ?a foaf:knows ?b }' | ./semantic draw - --from turtle > knows.svg
```

With `--rdfs`, the drawing includes [inferred facts](inference.md).

## Compact boxes

`--compact` leaves out what most readers do not need:

- The name below a label, and the class, which the color shows. A legend explains the colors. A class stays in the box if the color alone cannot tell it, for example because another class has the same color.
- Language tags such as `@en`, if the drawing has only one language.
- Prefixes of common RDFS and SKOS terms: `skos:altLabel` becomes `alternative label`.
- In the schema view, the number of labels, comments, and notes. Name one with `--only` to keep it.

To remove the other text too, choose the links to show with `--only`.

## Colors

To choose colors, add them to your [project file](cli.md#project-files):

```turtle
ex:Person :color "blue" .
ex:Company :color "orange" .
```

The colors are `blue`, `green`, `yellow`, `red`, `purple`, `orange`, `teal`, and `gray`. Like the other settings, they apply when you name no data files.

## Saved drawings

Save a drawing that you make often in the [project file](cli.md#project-files), under a name:

```turtle
@prefix ex: <https://example.org/ns#> .

[] :data "data/*.ttl" ;
   :drawing [
      :name "flows" ;
      :class ex:System ;
      :edge ex:DataFlow ;
      :edge-from ex:fromSystem ;
      :edge-to ex:toSystem ;
      :where [ ex:phase ex:Current ] ;
      :compact true
   ] .
```

Then draw it by name. An option replaces the saved setting, with all its values:

```sh
./semantic draw flows > current.svg
./semantic draw flows --where ex:phase=ex:Future > future.svg
./semantic draw --list
```

- The settings are `:view`, `:around`, `:depth`, `:class`, `:only`, `:hide`, `:where`, `:edge`, `:edge-from`, `:edge-to`, `:edge-label`, `:compact`, `:all`, and `:limit`. They work like the options with these names.
- Give several classes or predicates with commas: `:class ex:System, ex:Service`. In `:where`, write each predicate with its values: `[ ex:phase ex:Current, ex:Interim ; ex:active true ]`.
- An option cannot turn off a saved `:compact` or `:all`. Choosing another `--view` ignores a saved `:all`.
- Names cannot contain a dot or a slash, so they differ from file names. To draw a file without an extension, add `--from`.

`semantic` 0.7.0 and older cannot read a project file with a `:drawing`.

## Output formats

| Format | Use |
| --- | --- |
| `--to svg` | Opens in any browser. This is the default |
| `--to mermaid` | Text to paste into a `mermaid` code block, which GitHub and many Markdown tools draw |
| `--to dot` | Text for [Graphviz](https://graphviz.org), which has more layouts and copes with larger graphs |

In SVG, arrows go around boxes and labels, never behind them. A graph with too many long arrows, which can happen from about 1,000 boxes, is refused; use `--to dot` for those.

The same data always gives the same drawing, so you can commit drawings and compare them.
