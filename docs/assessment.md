# Assessment contract

Run `python scripts/memento.py --project studio review examples/preview.jsonl`
to see the input for the [example proposal](../examples/assessment.json).
The input includes normalized user and assistant text. Inspect it only in a
trusted environment. Tool traces and images are outside this text adapter.

## Admission

Copy the exact `snapshot_sha256` from review. Python derives the project,
agent, time, native session ID, turn count and recording digest. The proposal
cannot assign those fields. A rejection is also a decision.

```json
{
  "snapshot_sha256": "<digest returned by review>",
  "admitted": false,
  "reason": "Only formatting changed.",
  "signals": [],
  "summary": null,
  "operations": [],
  "lesson": null
}
```

For admission, provide a nonempty summary, a reason, at least one signal and at
least one operation. Choose distinct signals from `decision`, `unresolved_question`,
`non_obvious_constraint`, `reusable_failure_lesson` and `material_project_state_change`.
Each prose field allows 500 characters. Unknown fields fail validation.

| Operation type | Additional fields |
| --- | --- |
| `open_thread` | `id`, `kind` (decision, question, problem or work), `summary` |
| `update_thread` | `id`, `summary` |
| `resolve_thread` | `id`, `outcome` |
| `add_constraint` | `id`, `text` |
| `remove_constraint` | `id`, `reason` |
| `record_change` | `summary` |

Use lower-case kebab IDs. Updating an unknown thread or opening an existing
thread fails replay. Removing a missing constraint or resolving an absent thread
is idempotent. The briefing shows the session summary for each recent change.

## Optional lesson

A durable decision can change the briefing without creating a searchable lesson.
Set `lesson` to null in that case. Otherwise include every field below.

| Field | What belongs here |
| --- | --- |
| `title` | A claim of at most 80 characters |
| `wall` | The symptom and hidden cause. Its first 240 characters form the search description. |
| `resolution` | What worked, what failed and how the result was checked |
| `pitfalls` | A tempting mistake |
| `transfers_to` | Other situations that share the mechanism |
| `still_true` | What would invalidate the lesson |
| `keywords` | 1 to 12 searchable phrases, at most 60 characters each |

Prefer concrete terms. Use “unknown” for unsupported transfer claims. Machine
checks enforce structure and replay consistency. A human or agent must assess
the underlying claim against current evidence.

## Revision and recovery

Each project stores immutable JSON files keyed by native session ID and turn
count. A resumed session replaces its earlier contribution in full. A newer
rejection removes that session from the views. Invalid proposals fail before
writing, so the last valid decision remains available. Replaying an identical
proposal is safe. A conflicting assessment of an existing revision fails.

The optional `brief` view replays current records in completion order. It keeps
up to five recent changes and trims older entries to fit 7,200 compact JSON
characters. `omitted_counts` reports further trimming. A replacement that breaks
another session's dependent operation cannot be committed.

Writes serialize per project. If interrupted, check that no writer is running
before removing a stranded `.record.lock` directory. Use
`python scripts/memento.py --project PROJECT rebuild` to regenerate both views
from the records. Never clear `.rebuild-needed` manually. Use a local filesystem
supporting hard links for atomic publication of immutable files.
