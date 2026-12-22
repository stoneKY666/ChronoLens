"""Draw 5 CBDB-matched Tang poets and write tasks.json matching eval/tasks.json format."""

import csv
import json
import argparse
import random
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / 'cbdb.sqlite3'
CSV_PATH = HERE / 'tang_poets_wikipedia.csv'
OUT_PATH = HERE / 'tasks.json'

BIOMAIN_SQL = {
    'birth': ('生年', 'number', 'SELECT NULLIF(c_birthyear,0) FROM BIOG_MAIN WHERE c_personid=?'),
    'death': ('卒年', 'number', 'SELECT NULLIF(c_deathyear,0) FROM BIOG_MAIN WHERE c_personid=?'),
}
ADDR_SQL = "SELECT group_concat(DISTINCT a.c_name_chn) FROM BIOG_ADDR_DATA d JOIN ADDR_CODES a ON a.c_addr_id=d.c_addr_id WHERE d.c_personid=? AND d.c_addr_type=1"
ENTRY_SQL = "SELECT group_concat(DISTINCT c.c_entry_desc_chn) FROM ENTRY_DATA e JOIN ENTRY_CODES c ON c.c_entry_code=e.c_entry_code WHERE e.c_personid=?"


def add_gold(task, db):
    pid = task.get('person_id')
    if not pid:
        return
    gold = []
    for key, (desc, typ, sql) in BIOMAIN_SQL.items():
        row = db.execute(sql, (pid,)).fetchone()
        val = row[0] if row else None
        if val not in (None, '', 0):
            gold.append({'id': key, 'desc': desc, 'type': typ, 'value': val, 'sql': sql.replace('?', str(pid))})
    row = db.execute(ADDR_SQL, (pid,)).fetchone()
    if row and row[0]:
        gold.append({'id': 'native', 'desc': '籍贯（CBDB 基本地址）', 'type': 'text', 'value': row[0], 'sql': ADDR_SQL.replace('?', str(pid))})
    row = db.execute(ENTRY_SQL, (pid,)).fetchone()
    if row and row[0]:
        gold.append({'id': 'entry', 'desc': '入仕途径（CBDB 记载）', 'type': 'text', 'value': row[0], 'sql': ENTRY_SQL.replace('?', str(pid))})
    task['gold'] = gold


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=20261220)
    args = parser.parse_args()

    db = sqlite3.connect(str(DB_PATH))
    db.row_factory = sqlite3.Row

    with CSV_PATH.open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            name = row['name']
            rows = db.execute('SELECT c_personid FROM BIOG_MAIN WHERE c_dy=6 AND c_name_chn=?', (name,)).fetchall()
            if len(rows) == 1:
                row['_pid'] = int(rows[0][0])
                row['_person_id'] = int(rows[0][0])
            else:
                row['_pid'] = None

    matched = [r for r in csv.DictReader(open(CSV_PATH, encoding='utf-8-sig', newline='')) if r.get('_pid')]
    import sys
    print(f'CBDB-matched candidates: {len(matched)}', file=sys.stderr)
    # Re-read with the _pid attribute
    matched2 = []
    with CSV_PATH.open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            name = row['name']
            rows = db.execute('SELECT c_personid FROM BIOG_MAIN WHERE c_dy=6 AND c_name_chn=?', (name,)).fetchall()
            if len(rows) == 1:
                matched2.append((row, int(rows[0][0])))

    selected = random.Random(args.seed).sample(matched2, 5)

    tasks = []
    for i, (row, pid) in enumerate(selected, 1):
        name = row['name']
        tid = f'tang{i:02d}'
        task = {
            'id': tid,
            'request': f'唐代诗人{name}的生平',
            'category': 'person',
            'dynasty': '唐',
            'expect': 'lesson',
            'person_id': pid,
            'prompt': f'给高中生讲 10 分钟{name}',
            'gold': [],
        }
        add_gold(task, db)
        tasks.append(task)
        print(f'{tid} {name} person_id={pid} gold={len(task["gold"])}')

    db.close()

    manifest = {'source': 'data/tang_poets_wikipedia.csv + CBDB cbdb.sqlite3', 'tasks': tasks}
    OUT_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f'\nWritten to {OUT_PATH}')
