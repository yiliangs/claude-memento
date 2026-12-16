<div align="center">

# Claude Memento

**Three tiers of agent memory**

Claude Memento carries lessons from one session to the next.<br>
Your agent remembers what went wrong in your repo and what fixed it,<br>
so you don't have to solve the same problem twice.

[Try it offline](#try-it-offline) / [Graph search](#optional-graph-search) / [Setup](#use-it-on-your-project)

</div>

<pre align="center"><b>01   KEYWORDS</b>
At startup, the agent sees only
keywords from past sessions.

[eviction]     [<b>job queue</b>]   [email]
[<b>render cache</b>]   [export]
[seed]      [disk quota]  [prefetch]

==================================================================

<b>02   SEARCH INDEX</b>
A keyword finds candidate reports.
The agent compares their symptoms.

+------------------------------+  +------------------------------+
| <b>memory/1</b>      [render cache] |  | <b>workers/1</b>        [job queue] |
| High-res tiles exceed the    |  | Jobs sit in the queue while  |
| GPU memory limit.            |  | workers stand idle.          |
+------------------------------+  +------------------------------+
+------------------------------+  +------------------------------+
| <b>preview/1</b>     [render cache] |  | <b>export/1</b>         [job queue] |
| Changing the seed still      |  | A double click submits the   |
| shows the previous frame.    |  | same export twice.           |
+------------------------------+  +------------------------------+

==================================================================

<b>03   SESSION REPORTS</b>
The agent opens a matching report
for the fix from a past session.

+------------------------------+  +------------------------------+
| <b>preview/1</b>   Stale preview    |  | <b>export/1</b>    Duplicate export |
+------------------------------+  +------------------------------+
| A hard refresh still showed  |  | A double click sent two      |
| the old frame. The server    |  | requests for one export.     |
| had cached it under a key    |  | The queue treated them as    |
| that ignored the seed.       |  | two separate jobs.           |
|                              |  |                              |
| <b>Fix</b>                          |  | <b>Fix</b>                          |
| Include the seed in the      |  | Reuse one request ID for     |
| render cache key...          |  | both submissions...          |
+------------------------------+  +------------------------------+</pre>

## New seed, same picture

You change the seed in an image generator, but the preview stays the same.
Follow `render cache` through these shortened JSON excerpts from the [offline demo](examples/graph/lessons.json).

### 1. Startup context

The agent spots `render cache` in the project's startup keywords.

```json
{
  "lessons": 10,
  "phrases": [
    "eviction",
    "job queue",
    "render cache"
  ]
}
```

---

### 2. Index search

Both reports match `render cache`, but only `preview/1` describes the symptom.

```json
{
  "total": 2,
  "matches": [
    {
      "id": "memory/1",
      "title": "GPU memory spikes",
      "matched_fields": {
        "keywords": [
          "render cache"
        ]
      },
      "description": "High resolution tiles pushed memory above the device limit."
    },
    {
      "id": "preview/1",
      "title": "Stale preview",
      "matched_fields": {
        "keywords": [
          "render cache"
        ]
      },
      "description": "Changing the seed kept showing the previous frame."
    }
  ]
}
```

---

### 3. Report retrieval

The agent opens `preview/1` to see what fixed the stale preview.

```json
{
  "id": "preview/1",
  "lesson": {
    "title": "Stale preview",
    "keywords": [
      "seed",
      "render cache",
      "preview"
    ],
    "wall": "Changing the seed kept showing the previous frame.",
    "resolution": "Include the seed in the render cache key."
  }
}
```

**Ten lessons, two matches, one report opened.**

## Optional graph search

What if the same bug has a different name? A preview can ignore the seed,
a thumbnail can ignore the workspace, and a solver can ignore the tolerance.
In each case, the lookup key leaves out an input that changes the result.

Direct search is the default. [Graph search](scripts/lesson_graph.py) can follow up to
three reviewed links from a direct hit, even when the reports share no keywords.
Each additional result includes the path that led to it.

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
<summary><strong>Reproduce the three tiers and try graph search</strong></summary>

Create the sample project once. This writes ten lessons and five reviewed
links to `.demo/lab`.

```sh
python scripts/graph_demo.py --store .demo
```

Then inspect each tier and try the two-hop search.

```sh
python scripts/memento.py --store .demo --project lab topics
python scripts/memento.py --store .demo --project lab search "render cache"
python scripts/memento.py --store .demo --project lab report preview/1
python scripts/memento.py --store .demo --project lab search "stale preview" --expand graph --hops 2
```

Try searching for `hard refresh`. It's in the resolution of `preview/1`,
so you can read it in the report. The index searches only titles,
descriptions and keywords.

</details>

<details>
<summary><strong>What does each tier read?</strong></summary>

1. The [startup hook](scripts/memory_start.py) loads up to 12 project keywords
   from `topics.json`. Every keyword is searchable.
2. [Search](scripts/evidence.py) checks titles, descriptions and keywords in
   `index.json`. All terms must match the same entry unless you pass `--any`.
   Graph search also reads reviewed links. Both leave the reports closed.
3. `report` opens the selected lesson, verifies its digest and returns the
   source session and revision.

</details>

## What gets remembered?

The agent reviews a completed Claude Code or Codex recording and proposes
what to keep. Python verifies the source, checks the format and replays
the proposed changes against project state. A reviewer judges whether
the lesson holds up.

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
