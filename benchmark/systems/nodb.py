"""Baseline with no database: the LLM writes the whole lesson, charts included, from its own memory.
It exists to show that the benchmark separates grounded lessons from fluent invented ones.
Usage: python systems/nodb.py --request "..." --out runs/x/p01.json"""
import argparse, json, pathlib, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import llm  # noqa: E402

CHARTS = 'timeline_bar(year,n) line(x,y) map_points(name,lon,lat,n) route(seq,name,lon,lat,year) career(start,end,label) ranking(group,label,value) bar(label,value) stacked_bar(group,category,value) network(source,target)'
ap = argparse.ArgumentParser(); ap.add_argument('--request', required=True); ap.add_argument('--out', required=True)
a = ap.parse_args(); t0 = time.time()
prompt = f"""为课题「{a.request}」编排一堂 5–6 幕的中国历史可视化课。每幕选一种图型并给出画图用的数据（凭你的知识填写），再配一段不超过 150 字的简体中文旁白。
可用图型（括号内为必需列）：{CHARTS}
返回 JSON：{{"title": 标题, "question": 核心问题, "scenes": [{{"title": 幕标题, "intent": 本幕要回答的问题, "chart": 图型, "columns": [列名], "rows": [[...]], "narration": 旁白, "caption": 图注}}]}}"""
L = llm.chat([{'role': 'system', 'content': '你是历史老师，也会做数据可视化。输出 JSON。'}, {'role': 'user', 'content': prompt}],
             model='deepseek-flash', temperature=0.3, max_tokens=16000, cache=False)
L['request'] = a.request
L['meta'] = {'model': 'deepseek-flash', 'usage': dict(llm.USAGE), 'seconds': round(time.time() - t0), 'system': 'nodb'}
pathlib.Path(a.out).write_text(json.dumps(L, ensure_ascii=False))
