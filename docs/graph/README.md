# Experimental graph search

A query for **stale preview** finds a rendering lesson. The reviewed graph
connects it to a thumbnail bug in another subsystem. Both lookups omitted
an input that affected the output. A second hop reaches a solver whose
memoization key omitted the tolerance.

The first hop crosses a vocabulary gap. The second also brings back an
unrelated logout issue. An edge can be accurate and still lead away from
the current question.

## Try it offline

Download [index.html](index.html) and open the saved file in a browser.
The viewer replays Python results embedded in the file. Choose a query,
switch methods and select each node to inspect the report and path.
Relevance colors come from the hand-written case labels, never from the ranker.

To run the actual CLI, use Python 3.10+ from the checkout. Choose a new store
if you already have a `.demo/lab` directory.

```sh
python scripts/graph_demo.py --store .demo
python scripts/memento.py --store .demo --project lab search "stale preview" --expand direct
python scripts/memento.py --store .demo --project lab search "stale preview" --expand keywords
python scripts/memento.py --store .demo --project lab search "stale preview" --expand graph --hops 2 --limit 4 --budget 2048
python scripts/memento.py --store .demo --project lab report solver/1
```

The ordinary `search` command and SessionStart hook keep their original behavior.
With `--expand`, all three methods return compact JSON and rank direct hits first.
Expansion requires at least one direct hit. With no active links, graph mode returns
the direct matches alone.

- **Direct** matches the query against each index entry.
- **Keywords** issues a second search using any keyword from the direct hits.
  It removes duplicates and follows the original search ranking.
- **Graph** follows reviewed links from direct hits. One hop is the default.
  The CLI accepts up to three. Each neighbor includes a score and a path with
  the source, relation and rationale for each step.

## What the example measures

The [seven queries](../../examples/graph/cases.json), [ten synthetic lessons](../../examples/graph/lessons.json)
and [five links](../../examples/graph/links.json) were authored together.
The ranker sees the search terms only. Each method gets four slots and 2,048
bytes per query. The table sums returned query-report pairs across all cases.
A report relevant to two queries counts once for each query.

| Method | Relevant found | Off topic | Precision | Total response bytes |
| --- | ---: | ---: | ---: | ---: |
| Direct | 6 of 13 | 0 | 100% | 1,669 |
| Keywords | 7 of 13 | 5 | 58% | 2,818 |
| Graph, one hop | 10 of 13 | 2 | 83% | 3,267 |
| Graph, two hops | 12 of 13 | 5 | 71% | 5,207 |

These examples illustrate behavior. They cannot establish performance on a
new archive. The graph receives human supervision that the keyword methods
lack. The byte counts exclude the cost of proposing or reviewing links and
opening reports. The GPU memory case favors keyword expansion because a
useful neighbor has no link. The account-label case favors direct retrieval.
The audio query checks that a missing seed yields no expansion.

Run `python scripts/graph_demo.py` to reproduce the comparison in a temporary
store. Vary `--budget` and `--limit` to compare tighter bounds. Run with
`--refresh` to regenerate the embedded replay from the public fixtures.
Only synthetic reports are embedded, independent of `MEMENTO_HOME`.

## Review relationships

Use [`/connect-lessons`](../../.claude/commands/connect-lessons.md) from the
clone with a project and candidate IDs, or prepare the JSON yourself. An
agent can propose a relationship. The reviewer decides whether it holds.

```sh
python scripts/memento.py --store .demo --project lab links
python scripts/memento.py --store .demo --project lab links examples/graph/links.json
python scripts/memento.py --store .demo --project lab links examples/graph/links.json --replace
```

The first command exports active links. The second validates the proposed
set without writing. The last **replaces the entire project link set**.
Preserve any existing links you want to keep. An empty array clears the set.
Keep real proposals outside the checkout because they contain report excerpts.

Each link must name two distinct current reports in this project and cite a
verbatim excerpt of 8 to 240 characters from a text field in each report.
All six fields must be nonempty strings of at most 240 characters.
Validation checks the schema, relation, duplicates, excerpts and report
digests. A valid excerpt alone cannot prove a semantic relationship.

The writer takes the existing project lock, binds both endpoint digests and
atomically replaces `links.json` after validation. Records and the two derived
views stay unchanged. Superseded, rejected or changed endpoints make the link
inactive. Search reports their count in `stale_links`. Replacement requires
fresh review. Back up the link file with your project records because rebuilding
the index cannot reconstruct reviewer judgments.

## Ranking and cost

| Relationship | Direction | Weight |
| --- | --- | ---: |
| `same_failure` | Both ways | 1.0 |
| `shared_constraint` | Both ways | 0.8 |
| `transfers_to` | Source to target | 0.6 |

Multiply the link weights, then multiply by 0.75 for every hop after the first.
These are illustrative ranking preferences. They have no calibrated probability
interpretation. Each depth retains the strongest path to each node. Results
deduplicate across depths and favor higher scores, shorter paths and then
stable IDs. The traversal never returns a direct hit twice.

The graph query reads the compact index and project links. The original
reports are opened only for link validation or explicit report retrieval.
Building the in-memory adjacency list is linear in the number of links. A
bounded traversal processes each reachable node at most once per depth.

`--budget` caps the **entire serialized UTF-8 response**, including metadata,
path explanations and the final newline. A byte ceiling conservatively bounds
tokens for byte-level tokenizers without requiring a model-specific library.
It often leaves token capacity unused. It excludes prompt wrappers and separate
report requests. A prefix of the ranked list fits the cap. Check `truncated`
before treating the returned set as exhaustive.
