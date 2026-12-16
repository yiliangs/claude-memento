# Optional v0.1 archive workflow

The [current workflow](../README.md) uses on-demand retrieval. The earlier
archive workflow captures raw prompts and replies, calls configured model
providers and can push data to a Git remote. Use it only in a separate private
clone with a private remote. Model calls may incur charges.

## Capture and synthesis

| When | Script | Result |
| --- | --- | --- |
| UserPromptSubmit | `scripts/hook.py` | Appends a prompt to `transcripts/` and a placeholder to the monthly `short_log/` index |
| Stop | `scripts/hook_stop.py` | Adds the reply and fills per-turn fields |
| Scheduled | `scripts/synthesizer.py` | Converts completed transcripts into session logs and updates project cards |
| SessionStart | `scripts/session_start.py` | Loads the global, parent and current project cards when available |

Merge the [archive settings](settings.example.json) with your existing settings.
Set the absolute repository path and configure an OpenAI-compatible endpoint.
The per-turn client uses `ACTIVITY_LOG_API_BASE`, `ACTIVITY_LOG_API_KEY` and
`ACTIVITY_LOG_MODEL`. Set `ACTIVITY_LOG_SYNTH_API_BASE`, `ACTIVITY_LOG_SYNTH_API_KEY`
and `ACTIVITY_LOG_SYNTH_MODEL` to use a separate synthesis provider. Keep real
credentials out of the checkout.

Run `python scripts/synthesizer.py` on a schedule or use `run_synth.bat` on Windows.
Check the destination of the private remote before enabling the schedule. The
synthesizer can commit and push data and prune old transcripts. The sample
settings omit the earlier optional hook that pushed the entire working tree.

## Inspect the archive

From the archive clone, [`/audit`](../.claude/commands/audit.md) combines filters
and aggregations over the short log with reading the session logs and project cards.
For example, try `/audit what dead ends did I hit last week`.

- [Short log](../schemas/short_log_schema.md) defines a turn's index entry.
- [Long log](../schemas/long_log_schema.md) records the session's course, decisions, dead ends and open questions.
- [Project card](../schemas/project_card_schema.md) defines project state and update rules.
- [Tone](../schemas/tone.md) and [output rules](../schemas/output_rules.md) guide synthesis.

The included archive data is illustrative. The three-tier workflow reads its own
store and leaves these files alone.
