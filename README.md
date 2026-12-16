# Claude Memento

**Three-tier memory for coding agents.** Start with a handful of project
keywords. Search short descriptions when a problem looks familiar. Open the
full report only when the match looks useful.

Suppose a designer changes the seed and still sees yesterday's preview.
An agent can find the earlier investigation without loading its transcript
into every new session.

| Tier | What the agent sees | What Python reads |
| --- | --- | --- |
| 1 · Session start | `browser refresh`, `render cache`, `seed`, `stale preview` | Project vocabulary only |
| 2 · Search | **Include the seed in the render cache key** · A hard reload still returned the stale preview. | Titles, descriptions and keywords in a compact index |
| 3 · Report | Two seeds shared a key. Adding the seed fixed the collision. A regression test returned distinct frames. | The selected report and its source identity |

The [recall instructions](.claude/commands/recall.md) tell the agent when to
move between tiers. Python handles matching, revision selection and integrity
checks. The agent still has to decide whether an old fix applies to today's code.

## Can a rendering bug help diagnose a solver?

A preview ignores a changed seed. A solver reuses a result after its tolerance
changes. Both lookup keys omit an input. The experimental **graph search**
lets an agent follow reviewed links between such cases, even when the reports
share no keywords. Direct search stays the default.

[![Two hops from a stale preview to a solver bug, with one off-topic result](docs/graph/preview.png)](docs/graph/README.md)

[Download the interactive replay](docs/graph/index.html) with GitHub's
**Download raw file** button and open it locally. Switch between four
retrieval strategies and inspect individual reports. Run the same seven
hand-written cases offline with `python scripts/graph_demo.py`.
[See the methodology, limitations and CLI examples](docs/graph/README.md).

## Try the three tiers

Python 3.10+ and the standard library. The recording and assessment are synthetic.
These commands run offline without an API key or a running agent.

```sh
python scripts/memento.py --store .demo --project studio record examples/preview.jsonl examples/assessment.json
python scripts/memento.py --store .demo --project studio topics
python scripts/memento.py --store .demo --project studio search "hard reload" seed
python scripts/memento.py --store .demo --project studio report preview-demo/2
```

The search matches **hard reload** in the description and **seed** in the title
and keywords. Both must occur in the same entry. Try searching for **collision**
instead. That word is in the resolution, which the index never reads.

- `search --any` accepts a partial match. The default requires every term.
  Matching ignores case, spaces and hyphens. Results identify the matching fields.
- `verify examples/preview.jsonl` checks a recording against the saved digest.
  This checks identity. It cannot establish that the report's interpretation is correct.
- `brief` reconstructs active constraints, open questions and recent changes.
  This view is available on demand and stays out of startup context.

## Use it with a project

**Recall.** Merge [the optional SessionStart hook](docs/memory.settings.json)
into your Claude Code settings. Replace `<REPO>` with the absolute path to this
clone, using forward slashes. The hook uses the current Git repository's name
or the `project` override in `.claude/project.yaml`. It reads one project's
`topics.json` and shows at most 12 phrases. With no indexed lessons it stays silent.

From a Claude Code session in the Memento clone, use `/recall PROJECT PROBLEM`.
For work in another checkout, run the CLI using its absolute path. The agent
chooses the search terms and checks the evidence before applying a lesson.

**Remember.** Use [`/remember`](.claude/commands/remember.md) in this clone with
a project slug and a completed Claude Code or Codex JSONL recording. Alternatively,
use the CLI and write the proposal yourself following the
[assessment contract](docs/assessment.md).

```sh
python scripts/memento.py --project studio review examples/preview.jsonl
python scripts/memento.py --project studio record examples/preview.jsonl examples/assessment.json
```

Review prints normalized conversation text. Choose a trusted environment.
The CLI never calls a model or pushes to Git. Running slash commands uses
your configured agent and can send its input to your provider. Use only
recordings you can share with that provider.

The default store is `~/.claude-memento`. Override it with `MEMENTO_HOME` or
`--store`. Keep real assessments and memory outside public checkouts. The store
contains synthesized text and hashes. Raw recordings stay where you put them.

## How memory changes

1. The agent assesses a completed session. It may reject routine work, propose
   typed changes or also supply a reusable lesson.
2. [Python validates the proposal](scripts/session_records.py) and replays it
   against the project. An invalid update leaves the previous memory intact.
   The agent cannot rewrite the project briefing.
3. Each valid revision gets an immutable record. A resumed session contributes
   only its newest valid revision. Its old records remain available for audit.
4. [The retrieval code](scripts/evidence.py) builds the index from current
   lessons, then derives the vocabulary from the index. Recurring phrases take
   priority when at least eight phrases occur in multiple lessons. Rare terms
   remain searchable. A report's digest is checked before display.

The index is rebuilt on writes and searched linearly per project. The tradeoff
is simple recovery and low startup cost at the expense of slower writes for
large archives. The [tests](tests/test_memory.py) check which files each tier
opens, retrieval across fields, invalid revisions and source verification.

```sh
python -m unittest discover -s tests -v
```

## Existing installations

The [v0.1 archive workflow](docs/archive.md) remains available separately.
Its hooks, automatic summaries and project cards do not feed this store.
Disable the old SessionStart hook if you want keyword-only startup.

[MIT license](LICENSE)
