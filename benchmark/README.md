# AI 讲历史 benchmark

Scores any system that turns a history request into a lesson (scenes = chart + narration over CBDB).
Design doc: https://claude.ai/artifact/QoFwWe8myuFowZheFMGdjW

## What is here

| File | Role |
|---|---|
| `make_tasks.py` | Writes `tasks/tasks.json`: 37 requests (17 people, 5 groups, 4 places, 3 events, 8 traps), dev/test split, and gold facts computed by SQL on the frozen snapshot |
| `systems/proto.py` | Adapter for our prototype agent (`../agent`). `--no-revise` turns off its self-revision step (ablation) |
| `systems/nodb.py` | Baseline with no database: the LLM writes lesson and chart data from memory |
| `systems.json` | Name → command for each system under test |
| `bench.py` | `run` (call a system per task), `score` (layer 1 + LLM judge), `report` |
| `judge.py` | LLM judge prompts (deepseek-flash, set `JUDGE_MODEL` to change): claim labels, chart fit, lesson quality, trap honesty, gold-fact extraction |
| `report.py` | `report.md` (headline tables) and `report.html` (per-task drill-down) |
| `calibrate.py` | Sample 100 judged claims for teammates to label; Cohen's kappa judge vs people, people vs people, and judge vs a second model |
| `llm.py` | DeepSeek client with an on-disk cache (`cache/`), so rescoring is free and repeatable |

Needs: Python 3 standard library only, `DEEPSEEK_API_KEY` in `benchmark/.env` (copy `.env.example`; never commit it).

External dependencies are **not included in this repository**:

- `../raw/cbdb/cbdb_work.sqlite3` — the CBDB snapshot used for gold facts and SQL replay. `systems/proto.py` defaults to this path (`--db` overrides it).
- `../agent/agent.py` (with `../agent/prepare_db.py`) — the prototype agent adapter. `systems/proto.py` imports it and builds a lesson via `agent.build(request, db, out_dir)`; `--no-revise` keeps the first narration for the ablation. Without these files only the `nodb` baseline and the task/score/report tooling run.

## Interface a system must meet

A system is any command that accepts `--request "<text>" --out <file>` and writes lesson JSON:
`{title, question, scenes: [{title, intent, chart, sql, columns, rows, narration, caption, facts: [{id, description, sql, value}]}], refusal}`.
Chart types and required columns: timeline_bar(year,n) line(x,y) map_points(name,lon,lat,n) route(seq,name,lon,lat,year)
career(start,end,label) ranking(group,label,value) bar(label,value) stacked_bar(group,category,value) network(source,target).
Numbers that came from a fact query are wrapped as ⟦value⟧ in `narration`; anything else counts as a free number.

## Run

```
python make_tasks.py                                   # once; prints every gold value for a human check
python bench.py run --system nodb  --split dev --jobs 6
python bench.py run --system proto --split dev --jobs 5
python bench.py score runs/nodb-dev;  python bench.py score runs/proto-dev
python bench.py report runs/proto-dev runs/nodb-dev --out reports/dev
python bench.py score runs/x --no-judge                # layer 1 only, no API calls; writes scores.l1.json
```
Use the `test` split only for reported numbers; tune on `dev`.

## Metrics

Layer 1 (code): scenes built, SQL runs read-only on replay, stored rows = replayed rows, chart has required columns,
fact values = replayed values, share of narration numbers backed by a fact.
Layer 2 (judge, deepseek-flash by the team's choice; it is the same model family as the generators, so the human calibration matters):
claims labelled data / background / unsupported / contradicted / non_claim, twice in shuffled order, third vote on
disagreement; a `data` label must quote verified evidence or it is downgraded. Chart fit 1–5 per scene, lesson quality
1–5 per lesson, trap pass/fail. Gold facts: the judge reads what the lesson states (without seeing the reference), code compares.
Headline (definitions in `report.py`, each reported with its n):
- Faithfulness: per task, mean of replay match and claim support; averaged over tasks; a task with no lesson counts 0.
- Accuracy: gold facts stated correctly / all gold facts. Coverage and correct-when-stated are in the details table.
- Visual fit: judge chart fit on scenes whose data replays from the database only (invented chart data is not scored).
- Honesty: trap tasks passed. Statements with no specific number ("数百名") are marked vague, not wrong.

## Known limits

- The judge uses its own knowledge for `background` claims; calibrate against people before trusting those labels.
- Gold facts for places/groups depend on our definition (index address, entry code 36); a lesson using another
  definition can be marked wrong while being defensible. Tolerance is ±10–15% for counts.
- Event tasks have no gold facts (CBDB records people, not events); they are scored by the judge only.
- The task set is small (37); report counts, not only percentages. Honesty has n=4 per split.
- Number grounding trusts any ⟦…⟧ number; it does not re-check it against a fact value (all 566 in the dev run did match).
- The `data` label must quote evidence, but the quote is not checked against the rows; the judge sees 40 rows per scene.
