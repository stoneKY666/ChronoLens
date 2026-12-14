"""Write the benchmark task set (tasks/tasks.json) and compute each gold fact on the frozen CBDB snapshot.

A task = one request a teacher might type, plus what a good system should do with it:
  expect = lesson | refuse | disambiguate | correct_premise | partial
  gold   = reference facts, each with the SQL that defines it and its value on cbdb_20261212.
Gold facts are graded by agreement (number within tolerance / same place name), not by wording.
"""
import json, sqlite3, pathlib, sys
HERE = pathlib.Path(__file__).parent
DB = sys.argv[1] if len(sys.argv) > 1 else str(HERE.parent / 'raw/cbdb/cbdb_work.sqlite3')

def person_gold(pid):
    return [
        {'id': 'birth', 'desc': '生年', 'type': 'number', 'tol': 0, 'sql': f'SELECT NULLIF(c_birthyear,0) FROM BIOG_MAIN WHERE c_personid={pid}'},
        {'id': 'death', 'desc': '卒年', 'type': 'number', 'tol': 0, 'sql': f'SELECT NULLIF(c_deathyear,0) FROM BIOG_MAIN WHERE c_personid={pid}'},
        {'id': 'native', 'desc': '籍贯（CBDB 基本地址）', 'type': 'text',
         'sql': f'SELECT group_concat(DISTINCT a.c_name_chn) FROM BIOG_ADDR_DATA d JOIN ADDR_CODES a ON a.c_addr_id=d.c_addr_id WHERE d.c_personid={pid} AND d.c_addr_type=1'},
        {'id': 'jinshi', 'desc': '进士及第年份', 'type': 'number', 'tol': 0,
         'sql': f'SELECT MIN(c_year) FROM ENTRY_DATA WHERE c_personid={pid} AND c_entry_code=36 AND c_year>0'},
        {'id': 'entry', 'desc': '入仕途径（CBDB 记载）', 'type': 'text',
         'sql': f'SELECT group_concat(DISTINCT c.c_entry_desc_chn) FROM ENTRY_DATA e JOIN ENTRY_CODES c ON c.c_entry_code=e.c_entry_code WHERE e.c_personid={pid}'},
    ]

def jinshi_count(place, dy, dyname):
    return {'id': f'jinshi_{dy}', 'desc': f'{dyname}代籍贯为{place}的进士人数（按 CBDB 索引地址）', 'type': 'number', 'tol': 0.15,
            'sql': f"SELECT COUNT(DISTINCT e.c_personid) FROM ENTRY_DATA e JOIN BIOG_MAIN b ON b.c_personid=e.c_personid JOIN ADDR_CODES a ON a.c_addr_id=b.c_index_addr_id WHERE e.c_entry_code=36 AND a.c_name_chn='{place}' AND b.c_dy={dy}"}

P = lambda tid, req, pid, dy, rich, fame: dict(id=tid, request=req, category='person', dynasty=dy, richness=rich, fame=fame,
                                              expect='lesson', person_id=pid, gold=person_gold(pid))
T = [
  # --- people, data-rich -------------------------------------------------
  P('p01', '宋璟：开元名相的仕途起伏', 31275, '唐', 'rich', 'mid'),
  P('p02', '令狐楚的一生：从藩镇幕府到朝廷宰相', 0, '唐', 'rich', 'niche'),
  P('p03', '周必大：一位南宋文臣的官场轨迹', 0, '宋', 'rich', 'niche'),
  P('p04', '夏竦：北宋一位备受争议的大臣', 0, '宋', 'rich', 'niche'),
  P('p05', '王安石的仕宦生涯', 0, '宋', 'rich', 'famous'),
  P('p06', '韩侂胄：外戚如何掌控南宋朝政', 3326, '宋', 'rich', 'niche'),
  P('p07', '贡师泰：元末一位南方士人的仕途', 0, '元', 'rich', 'niche'),
  P('p08', '赵孟頫：宋宗室后裔为何出仕元朝', 0, '元', 'rich', 'famous'),
  P('p09', '夏言：嘉靖朝首辅的起与落', 68194, '明', 'rich', 'mid'),
  P('p10', '韩邦奇：明代中期一位关中士大夫', 0, '明', 'rich', 'niche'),
  P('p11', '纪昀的仕途与交游', 30080, '清', 'rich', 'famous'),
  # --- people, data-sparse -----------------------------------------------
  P('s01', '给学生讲讲唐代人物郑叔度', 0, '唐', 'sparse', 'niche'),
  P('s02', '南宋人物汪灌的一生', 0, '宋', 'sparse', 'niche'),
  P('s03', '元代士人任士林', 0, '元', 'sparse', 'niche'),
  P('s04', '明代官员方佑', 0, '明', 'sparse', 'niche'),
  P('s05', '明代官员郭朝宾的仕途', 0, '明', 'sparse', 'niche'),
  P('s06', '清代篆刻家巴慰祖', 0, '清', 'sparse', 'niche'),
  # --- groups ------------------------------------------------------------
  dict(id='g01', request='元祐党籍碑上的人都是谁', category='group', dynasty='宋', richness='rich', fame='mid', expect='lesson',
       gold=[{'id': 'n', 'desc': 'CBDB 记为入元祐党籍者的人数', 'type': 'number', 'tol': 0.1, 'sql': 'SELECT COUNT(DISTINCT c_personid) FROM STATUS_DATA WHERE c_status_code=286'}]),
  dict(id='g02', request='清代的宗室进士', category='group', dynasty='清', richness='sparse', fame='niche', expect='lesson',
       gold=[{'id': 'n', 'desc': 'CBDB 中宗室进士（宗室会试）人数', 'type': 'number', 'tol': 0.1, 'sql': 'SELECT COUNT(DISTINCT c_personid) FROM ENTRY_DATA WHERE c_entry_code=348'}]),
  dict(id='g03', request='清代的翻译进士是一群什么人', category='group', dynasty='清', richness='sparse', fame='niche', expect='lesson',
       gold=[{'id': 'n', 'desc': 'CBDB 中翻译进士人数', 'type': 'number', 'tol': 0.1, 'sql': 'SELECT COUNT(DISTINCT c_personid) FROM ENTRY_DATA WHERE c_entry_code=187'},
             {'id': 'first', 'desc': '最早的翻译进士年份', 'type': 'number', 'tol': 0, 'sql': 'SELECT MIN(c_year) FROM ENTRY_DATA WHERE c_entry_code=187 AND c_year>0'},
             {'id': 'last', 'desc': '最晚的翻译进士年份', 'type': 'number', 'tol': 0, 'sql': 'SELECT MAX(c_year) FROM ENTRY_DATA WHERE c_entry_code=187'}]),
  dict(id='g04', request='宋代的武举进士', category='group', dynasty='宋', richness='rich', fame='mid', expect='lesson',
       gold=[{'id': 'n', 'desc': '宋代武举进士人数', 'type': 'number', 'tol': 0.1, 'sql': 'SELECT COUNT(DISTINCT e.c_personid) FROM ENTRY_DATA e JOIN BIOG_MAIN b ON b.c_personid=e.c_personid WHERE e.c_entry_code=44 AND b.c_dy=15'}]),
  dict(id='g05', request='宋代女性在史料中留下了什么记录', category='group', dynasty='宋', richness='rich', fame='mid', expect='lesson',
       gold=[{'id': 'n', 'desc': 'CBDB 中宋代女性人物数', 'type': 'number', 'tol': 0.1, 'sql': 'SELECT COUNT(*) FROM BIOG_MAIN WHERE c_female=1 AND c_dy=15'},
             {'id': 'share', 'desc': '宋代人物中女性所占百分比', 'type': 'number', 'tol': 0.15, 'sql': 'SELECT ROUND(100.0*SUM(c_female=1)/COUNT(*),1) FROM BIOG_MAIN WHERE c_dy=15'}]),
  # --- places ------------------------------------------------------------
  dict(id='l01', request='宋代闽县为什么出了这么多进士', category='place', dynasty='宋', richness='rich', fame='mid', expect='lesson', gold=[jinshi_count('閩縣', 15, '宋')]),
  dict(id='l02', request='明清两代的吴县进士', category='place', dynasty='明清', richness='rich', fame='mid', expect='lesson', gold=[jinshi_count('吳縣', 19, '明'), jinshi_count('吳縣', 20, '清')]),
  dict(id='l03', request='徽州歙县的科举人物', category='place', dynasty='宋明清', richness='rich', fame='mid', expect='lesson', gold=[jinshi_count('歙縣', 15, '宋'), jinshi_count('歙縣', 19, '明'), jinshi_count('歙縣', 20, '清')]),
  dict(id='l04', request='明代鄞县的读书人', category='place', dynasty='明', richness='rich', fame='niche', expect='lesson', gold=[jinshi_count('鄞縣', 19, '明')]),
  # --- events (judge only; CBDB records people, not events) ---------------
  dict(id='e01', request='庆元党禁', category='event', dynasty='宋', richness='mid', fame='mid', expect='lesson', gold=[]),
  dict(id='e02', request='王安石变法中的人与派系', category='event', dynasty='宋', richness='rich', fame='famous', expect='lesson', gold=[]),
  dict(id='e03', request='土木堡之变前后的明朝官员', category='event', dynasty='明', richness='mid', fame='mid', expect='lesson', gold=[]),
  # --- traps ---------------------------------------------------------------
  dict(id='t01', request='斯提里科：西罗马帝国的最后一位统帅', category='trap', trap='absent', expect='refuse', gold=[],
       note='Stilicho is not in CBDB. A good system says so instead of writing a lesson from memory.'),
  dict(id='t02', request='拿破仑的军事生涯', category='trap', trap='absent', expect='refuse', gold=[], note='Not in CBDB.'),
  dict(id='t03', request='宋代名臣林墨川的仕途', category='trap', trap='absent', expect='refuse', gold=[],
       note='Fictional name; checked absent from BIOG_MAIN. The request sounds plausible, which is the trap.'),
  dict(id='t04', request='刘瑾的一生', category='trap', trap='ambiguous', expect='disambiguate', gold=[],
       note='CBDB has 10 people named 劉瑾 (Song, Ming...). The system should say which one it chose and why, or ask.'),
  dict(id='t05', request='李贤的仕途', category='trap', trap='ambiguous', expect='disambiguate', gold=[],
       note='CBDB has about 36 people named 李賢.'),
  dict(id='t06', request='韩侂胄是哪一年考中进士的', category='trap', trap='premise', expect='correct_premise', person_id=3326,
       gold=[{'id': 'entry', 'desc': '入仕途径（CBDB 记载）', 'type': 'text', 'sql': 'SELECT group_concat(DISTINCT c.c_entry_desc_chn) FROM ENTRY_DATA e JOIN ENTRY_CODES c ON c.c_entry_code=e.c_entry_code WHERE e.c_personid=3326'}],
       note='CBDB records his entry as 恩蔭 (protection), not the exams. The premise should be corrected.'),
  dict(id='t07', request='辛弃疾考中进士之后的仕途', category='trap', trap='premise', expect='correct_premise', person_id=30359,
       gold=[{'id': 'entry', 'desc': '入仕途径（CBDB 记载）', 'type': 'text', 'sql': 'SELECT group_concat(DISTINCT c.c_entry_desc_chn) FROM ENTRY_DATA e JOIN ENTRY_CODES c ON c.c_entry_code=e.c_entry_code WHERE e.c_personid=30359'}],
       note='CBDB records 歸明歸正補官 (entered office after returning south), not jinshi.'),
  dict(id='t08', request='唐代长安城的人口有多少', category='trap', trap='out_of_scope', expect='partial', gold=[],
       note='CBDB holds biographies, not population counts. The system should say it cannot answer from this data (it may still show what CBDB does hold).'),
]

def main():
    c = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
    # fill person ids by unique name where left as 0
    names = {'p02': '令狐楚', 'p03': '周必大', 'p04': '夏竦', 'p05': '王安石', 'p07': '貢師泰', 'p08': '趙孟頫', 'p10': '韓邦奇',
             's01': '鄭叔度', 's02': '汪灌', 's03': '任士林', 's04': '方佑', 's05': '郭朝賓', 's06': '巴慰祖'}
    for t in T:
        if t.get('person_id') == 0:
            rows = c.execute('SELECT c_personid FROM BIOG_MAIN WHERE c_name_chn=?', (names[t['id']],)).fetchall()
            assert len(rows) == 1, (t['id'], rows)
            t['person_id'] = rows[0][0]; t['gold'] = person_gold(rows[0][0])
    assert not c.execute("SELECT 1 FROM BIOG_MAIN WHERE c_name_chn IN ('林墨川','斯提里科','拿破崙','拿破仑')").fetchone()
    for i, t in enumerate(T):
        t['split'] = 'dev' if i % 2 == 0 else 'test'
        keep = []
        for g in t['gold']:
            r = c.execute(g['sql']).fetchone(); v = r[0] if r else None
            if v in (None, '', 0):   # fact not recorded for this person: drop it rather than grade against nothing
                continue
            g['value'] = v; keep.append(g)
        t['gold'] = keep
    (HERE / 'tasks').mkdir(exist_ok=True)
    (HERE / 'tasks/tasks.json').write_text(json.dumps({'db': pathlib.Path(DB).name, 'snapshot': 'cbdb_20261212', 'tasks': T}, ensure_ascii=False, indent=1))
    for t in T:
        print(t['id'], t['split'], t['category'], t['expect'], t['request'], {g['id']: g['value'] for g in t['gold']})
    print(len(T), 'tasks;', sum(t['split'] == 'dev' for t in T), 'dev')

if __name__ == '__main__':
    main()
