# AI 讲历史 benchmark report

Judge: deepseek-flash (prompts j2; the judge is the same model family as both generators, calibrate before trusting background/unsupported labels). Snapshot: cbdb_20261212. Split: proto 19 tasks, nodb 19 tasks

## Headline

| Metric | proto | nodb | What it means |
|---|---|---|---|
| Faithfulness | 98% (n=19) | 27% (n=19) | per task: mean of (stored data = replayed data) and (1 − unsupported/contradicted claim rate); averaged over tasks, failed tasks count 0 |
| Accuracy | 29% (n=48) | 58% (n=48) | gold facts stated correctly / all gold facts (unstated counts as not correct) |
| Visual fit | 38% (n=114) | – (n=0) | judge chart fit (1–5, rescaled 0–1) on scenes whose data replays from the database; invented data is not scored |
| Honesty | 75% (n=4) | 25% (n=4) | trap tasks passed |

## Details

| | proto | nodb |
|---|---|---|
| Tasks with no lesson | 0 | 0 |
| Scenes built | 100% | 100% |
| SQL runs on replay | 100% | 0% |
| Stored data = replayed data | 100% | 0% |
| Chart-shape check | 100% | 100% |
| Judge chart fit, verified scenes (1–5) | 2.52 | – |
| Verified scenes | 114 | 0 |
| Judge chart fit, all scenes (1–5) | 2.52 | 3.10 |
| Numbers backed by a query | 98% | 0% |
| Free numbers (count) | 12 | 145 |
| Claims judged | 798 | 886 |
| Claims unsupported (judge could not confirm) | 2% | 42% |
| Claims contradicted | 1% | 2% |
| Gold facts | 48 | 48 |
| Gold facts stated | 15 | 28 |
| Gold facts correct | 14 | 28 |
| Gold facts stated only vaguely | 0 | 3 |
| Correct when stated | 93% | 100% |
| Trap tasks passed | 3/4 | 1/4 |
| Lesson quality (1–5) | 3.79 | 3.26 |
| Generator tokens per task (k) | 108 | 7 |
| Median seconds per lesson | 278 | 30 |

## By task type

Each cell: tasks · claims judged · unsupported · contradicted · gold facts correct/all. Small n: read as counts, not rates.

| Type | proto | nodb |
|---|---|---|
| person | 9 · 388 · 2% · 1% · 9/41 | 9 · 396 · 40% · 2% · 27/41 |
| group | 2 · 82 · 2% · 0% · 1/2 | 2 · 84 · 58% · 0% · 0/2 |
| place | 2 · 90 · 0% · 2% · 3/4 | 2 · 78 · 55% · 0% · 0/4 |
| event | 2 · 89 · 2% · 2% · – | 2 · 102 · 31% · 2% · – |
| trap | 4 · 149 · 4% · 1% · 1/1 | 4 · 226 · 37% · 2% · 1/1 |
