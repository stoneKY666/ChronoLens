"""Adapter: our prototype agent (../../agent/agent.py) as a benchmark system.
Usage: python systems/proto.py --request "..." --out runs/x/p01.json [--no-revise]"""
import argparse, json, pathlib, sys, tempfile
AGENT = pathlib.Path(__file__).resolve().parents[2] / 'agent'
sys.path.insert(0, str(AGENT))
import agent  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument('--request', required=True); ap.add_argument('--out', required=True)
ap.add_argument('--no-revise', action='store_true'); ap.add_argument('--db', default=str(AGENT.parent / 'raw/cbdb/cbdb_work.sqlite3'))
a = ap.parse_args()
if a.no_revise:          # ablation: keep the first narration, still record the verifier's labels
    agent.revise = lambda conn, lesson, scene: scene.update(claims_before=scene.get('claims', []), narration_before=scene.get('narration'))
with tempfile.TemporaryDirectory() as d:
    L = agent.build(a.request, a.db, d)
pathlib.Path(a.out).write_text(json.dumps(L, ensure_ascii=False, default=str))
