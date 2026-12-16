<div align="center">

# Claude Memento

**Your coding agent fixed this bug last month. Can it find the fix today?**

Memento turns lessons from Claude Code and Codex sessions into searchable
project memory. An agent starts with a few keywords and opens a report
only when it finds a promising match.

[Try it offline](#try-it-offline) / [Graph search](#one-bug-three-disguises) / [Setup](#use-it-on-your-project)

</div>

## From symptom to fix

You change the seed, but the preview stays the same. The agent can trace
the symptom to a past fix.

<div align="center">

```text
+-------------------------------+
| 1   START         topics.json |
|     render cache, geometry,   |
|     gpu memory, ...           |
+---------------+---------------+
.               |               .
.        "stale preview"        .
.               v               .
+-------------------------------+
| 2   SEARCH         index.json |
|     preview/1                 |
|     New seed, same frame.     |
+---------------+---------------+
.               |               .
.        open preview/1         .
.               v               .
+-------------------------------+
| 3   REPORT          preview/1 |
|     Include the seed in the   |
|     render cache key.         |
+-------------------------------+
```

</div>

The optional Claude Code startup hook shows **up to 12 project keywords**.
Search reads short index entries. Only the last step opens the chosen
report, checks its digest and returns the fix with its source session.

## One bug, three disguises

What does a stale preview have in common with a wrong avatar and an
outdated solver result? **Each lookup key left out an input that changes
the answer.** The three reports share no keywords.

Experimental graph search follows reviewed links up to three hops from
a direct hit. Here are two hops from `stale preview`.

```text
preview/1   Key omits seed
    |
    +-- same_failure
        avatar/1
        Key omits workspace ID
        |
        +-- same_failure
        |   solver/1
        |   Key omits tolerance
        |
        +-- shared_constraint
            logout/1
            Stale label (a miss)
```

The logout bug also involves switching workspaces. Its fix clears client
state, so following that branch would send the agent down the wrong path.
**Direct search is the default.** When you opt into graph search, each
additional result shows the path that led to it.

[Download the interactive replay](docs/graph/index.html) with GitHub's
**Download raw file** button. Open the saved HTML to switch between direct
search, keyword expansion and graph traversal. The [seven synthetic cases](docs/graph/README.md)
include one where keywords find a lesson the graph misses.

## Try it offline

From the repository root, run the comparison with Python 3.10 or newer.
The demo uses synthetic data and the standard library. No API key required.

```sh
python scripts/graph_demo.py
```

<details>
<summary><strong>Run the diagram example step by step</strong></summary>

Create the sample project once. This writes ten lessons and five reviewed
links to `.demo/lab`.

```sh
python scripts/graph_demo.py --store .demo
```

Then inspect each tier and try the two-hop search.

```sh
python scripts/memento.py --store .demo --project lab topics
python scripts/memento.py --store .demo --project lab search "stale preview"
python scripts/memento.py --store .demo --project lab report preview/1
python scripts/memento.py --store .demo --project lab search "stale preview" --expand graph --hops 2
```

Try searching for `hard refresh`. It's in the resolution of `preview/1`,
so you can read it in the report. The index searches only titles,
descriptions and keywords.

</details>

## What gets remembered?

The agent proposes what a future session should know. Python verifies
which recording the agent reviewed, checks the proposal format and tests
whether the changes can be applied to the project. A reviewer still has
to judge whether the lesson is true.

```text
Completed session (.jsonl)
        |
     review     Agent proposes
        |
     record     Python validates
        |
        +-- Invalid? Stop here.
        v
Immutable session revision
        |
        +-- Rejected -> audit
        |
        +-- Admitted -> brief
              |
              +-- Has a lesson?
                    |
                    v
                index.json
                    |
                    v
                topics.json
```

- **A decision can change the project without becoming a lesson.**
  `brief` reconstructs active constraints, open questions and recent changes.
  Only admitted revisions with a lesson enter search.
- **Resuming a session replaces its contribution.** The latest valid revision
  counts. A rejection retires the earlier lesson. An invalid proposal leaves
  the previous memory intact. Older records remain available for audit.
- **Links belong to exact revisions.** Each link cites both reports.
  Graph search skips a link if either endpoint changes or leaves the index.
  It can follow links without opening either report.

[Assessment contract](docs/assessment.md) / [Index and search](scripts/evidence.py) / [Graph ranking and limits](docs/graph/README.md#ranking-and-cost)

## Use it on your project

Run these commands in Claude Code from the Memento clone. Use a short
project name in place of `PROJECT`.

- [`/remember PROJECT FILE`](.claude/commands/remember.md) reviews a completed
  Claude Code or Codex JSONL recording and proposes what to keep.
- [`/recall PROJECT PROBLEM`](.claude/commands/recall.md) searches prior work
  and checks whether a fix still applies.
- [`/connect-lessons PROJECT PROBLEM`](.claude/commands/connect-lessons.md)
  proposes links with an excerpt from each report for review.

To **load keywords at startup**, merge the [optional hook](docs/memory.settings.json) into
Claude Code settings. Replace `<REPO>` with the absolute path to this clone
using forward slashes. The hook uses the Git repository name or the
`project` override in `.claude/project.yaml`. It stays silent until the
project has searchable lessons.

<details>
<summary><strong>Use the Python CLI without an agent</strong></summary>

Run `python scripts/memento.py --help` for the full command list.
To see how an assessment becomes a record, try this [sample proposal](examples/assessment.json).

```sh
python scripts/memento.py --store .demo --project studio review examples/preview.jsonl
python scripts/memento.py --store .demo --project studio record examples/preview.jsonl examples/assessment.json
```

</details>

**Privacy.** The Python CLI works locally. It stores synthesized text and
hashes in `~/.claude-memento` unless you set `MEMENTO_HOME` or `--store`.
Raw recordings stay in place. The `review` command prints conversation
text, and slash commands can send that text to your agent provider.
Keep real recordings, proposals and stores outside public checkouts.

## Development

The [tests](tests/) check which files each tier reads, revision handling,
link validity, traversal and response size.

```sh
python -m unittest discover -s tests -v
```

The [v0.1 archive workflow](docs/archive.md) remains separate. Disable its
old SessionStart hook if you want keyword-only startup.

[MIT license](LICENSE)
