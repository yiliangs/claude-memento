<div align="center">

# Claude Memento

**Three layers of agent memory**

Find a fix from a past Claude Code or Codex session without filling the
next one with old conversations.

[Try it offline](#try-it-offline) / [Graph search](#one-bug-three-disguises) / [Setup](#use-it-on-your-project)

</div>

## New seed, same picture

You change the seed in an image generator. The preview stays the same.
Memento has ten lessons on file. How much does your agent need to read?

<pre align="center">   ____________________
  / <b>01  LOAD TOPICS  </b>/|
 /__________________/ |
| [email] [export]  | |
| [<a href="#1-load-topics"><b>render cache</b></a>]    | |
| [disk quota] ...  | /
|___________________|/&#32;
   __________________________
  / <b>02  SEARCH THE INDEX   </b>/|
 /________________________/ |
| render cache    2 of 10 | |
| ----------------------- | |
|   GPU memory spikes     | |
|   Tiles fill GPU RAM.   | |
|                         | |
| &gt; <a href="#2-search-the-index"><b>Stale preview</b></a>         | |
|   New seed, same frame. | /
|_________________________|/&#32;
   _______________________________
  / <b>03  OPEN THE REPORT         </b>/|
 /_____________________________/ |
| preview/1      Stale preview | |
| ---------------------------- | |
|           Seed 7    Seed 8   | |
|          +-------+ +-------+ | |
|          | *  /\ | | *  /\ | | |
| Before   |___/  \| |___/  \| | |
|          +-------+ +-------+ | |
|                              | |
|  <a href="#3-open-the-report"><b>Include seed in cache key.</b></a>  | |
|                              | |
|          +-------+ +-------+ | |
|          | *  /\ | | /\  * | | |
| After    |___/  \| |/  \___| | |
|          +-------+ +-------+ | /
|______________________________|/&#32;</pre>

**Ten lessons, two matches, one report opened.** Both matches mention the
render cache. The descriptions tell the agent which one explains the stale
preview. Select a highlighted phrase to see how that layer works.

## One bug, three disguises

The preview, avatar and solver reports have no keywords in common.
Yet all three fixes follow the same rule. **Include every input that
changes the result in the lookup key.**

<pre align="center">+-------+            +-------+
| *  /\ |            |    .-/|
|___/  \|            |_.-'  ||
+-------+            +-------+
<b>PREVIEW                SOLVER</b>
seed                tolerance
\                 /
\             /
\         /
+-------+
|  (o)  |
| /___\ |
+-------+
<b>AVATAR</b>
workspace ID
:
:
[ LOGOUT ]
stale label</pre>

The solid lines connect reports with the same failure. The dotted link
captures a weaker clue. The logout issue also involves switching
workspaces, but its fix clears client state.

**Direct search is the default.** The experimental graph can follow up to
three reviewed links from a direct hit. Each additional result shows its
path, so the agent can judge whether to follow that lead.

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
python scripts/memento.py --store .demo --project lab search "render cache"
python scripts/memento.py --store .demo --project lab report preview/1
python scripts/memento.py --store .demo --project lab search "stale preview" --expand graph --hops 2
```

Try searching for `hard refresh`. It's in the resolution of `preview/1`,
so you can read it in the report. The index searches only titles,
descriptions and keywords.

</details>

## Inside the three layers

### 1. Load topics

The [Claude Code startup hook](scripts/memory_start.py)
reads only `topics.json`. It gives the agent up to 12 phrases from the
project's lessons. Every phrase is searchable. Less frequent phrases can
still match a query even if they didn't appear at startup.

### 2. Search the index

[Search](scripts/evidence.py) checks titles, short
descriptions and keywords in `index.json`. Multiple terms must match the
same entry unless you pass `--any`. Optional [graph search](scripts/lesson_graph.py)
also reads reviewed links. Both searches leave the full reports closed.

### 3. Open the report

`report preview/1` opens one synthesized lesson,
verifies its digest and returns the source session and revision. In this
case a hard refresh failed because the server kept reusing the same
cache entry for two seeds.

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
