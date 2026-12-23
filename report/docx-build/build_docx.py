"""Rebuild G09_史镜ChronoLens_期末报告修订稿.pdf as an editable .docx (python-docx).

Sections 1, 2, 3, 6, 8 and the figure captions are copied word for word from the PDF text (src/report.txt).
摘要, §4, §5, §7 and the last source line are left as marked slots (【待替换：…】) for the new text.
Styles follow the PDF: A4, Microsoft YaHei for headings and labels (teal #15564E), SimSun body (#172E33),
teal header rows in tables, light callout boxes, orange 【待填】 labels.
    python build_docx.py   ->  G09_史镜ChronoLens_期末报告.docx
"""
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Cm, RGBColor, Emu

HERE = Path(__file__).resolve().parent
FIG = HERE / 'figures'
TEAL, INK, GREY, ORANGE = RGBColor(0x15, 0x56, 0x4E), RGBColor(0x17, 0x2E, 0x33), RGBColor(0x52, 0x66, 0x6A), RGBColor(0x99, 0x46, 0x1D)
HEI, SONG = 'Microsoft YaHei', 'SimSun'
BODY_PT = 11

doc = Document()


def fonts(run, face, size=None, bold=None, color=None, latin=None):
    run.font.name = latin or face
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn('w:rFonts'))
    if rf is None:
        rf = OxmlElement('w:rFonts'); rpr.insert(0, rf)
    for k in ('w:ascii', 'w:hAnsi', 'w:cs'):
        rf.set(qn(k), latin or face)
    rf.set(qn('w:eastAsia'), face)
    if size: run.font.size = Pt(size)
    if bold is not None: run.font.bold = bold
    if color is not None: run.font.color.rgb = color
    return run


def para(text='', face=SONG, size=BODY_PT, bold=False, color=INK, before=0, after=2, line=1.15, align=None, keep=False):
    p = doc.add_paragraph()
    f = p.paragraph_format
    f.space_before, f.space_after, f.line_spacing = Pt(before), Pt(after), line
    if align is not None: p.alignment = align
    if keep: f.keep_with_next = True
    if text: fonts(p.add_run(text), face, size, bold, color)
    return p


def runs(p, parts):
    """parts: list of (text, face, size, bold, color)."""
    for t, face, size, bold, color in parts:
        fonts(p.add_run(t), face, size, bold, color)
    return p


def shade(el, fill):
    pr = el.get_or_add_tcPr() if el.tag == qn('w:tc') else el.get_or_add_pPr()
    sh = OxmlElement('w:shd'); sh.set(qn('w:val'), 'clear'); sh.set(qn('w:color'), 'auto'); sh.set(qn('w:fill'), fill)
    pr.append(sh)


def borders(cell, **sides):
    """sides: top/bottom/left/right = (size_eighths_pt, color) or None for no border."""
    tcPr = cell._tc.get_or_add_tcPr()
    b = OxmlElement('w:tcBorders')
    for side in ('top', 'left', 'bottom', 'right'):
        e = OxmlElement(f'w:{side}')
        v = sides.get(side)
        if v:
            e.set(qn('w:val'), 'single'); e.set(qn('w:sz'), str(v[0])); e.set(qn('w:color'), v[1])
        else:
            e.set(qn('w:val'), 'nil')
        b.append(e)
    tcPr.append(b)


def margins(cell, top=60, bottom=60, left=100, right=100):
    tcPr = cell._tc.get_or_add_tcPr(); m = OxmlElement('w:tcMar')
    for k, v in (('top', top), ('bottom', bottom), ('start', left), ('end', right)):
        e = OxmlElement(f'w:{k}'); e.set(qn('w:w'), str(v)); e.set(qn('w:type'), 'dxa'); m.append(e)
    tcPr.append(m)


def cell_text(cell, text, face=SONG, size=10.5, bold=False, color=INK, align=None):
    cell.text = ''
    lines = text.split('\n')
    p = cell.paragraphs[0]
    for i, ln in enumerate(lines):
        if i: p = cell.add_paragraph()
        f = p.paragraph_format; f.space_before = f.space_after = Pt(0); f.line_spacing = 1.2
        if align is not None: p.alignment = align
        fonts(p.add_run(ln), face, size, bold, color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def table(header, rows, widths, first_col_label=True, zebra=True, header_sizes=None):
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for j, h in enumerate(header):
        c = t.rows[0].cells[j]
        cell_text(c, h, HEI, 10, True, RGBColor(0xFF, 0xFF, 0xFF)); shade(c._tc, '15564E')
        borders(c); margins(c)
    for i, row in enumerate(rows, 1):
        for j, v in enumerate(row):
            c = t.rows[i].cells[j]
            if j == 0 and first_col_label:
                cell_text(c, v, HEI, 10, True, TEAL)
            elif v.startswith('【待填】'):
                cell_text(c, v, HEI, 10, False, ORANGE, WD_ALIGN_PARAGRAPH.CENTER)
            else:
                cell_text(c, v, SONG, 10.5)
            if zebra and i % 2 == 1: shade(c._tc, 'F2F5F4')
            borders(c, bottom=(4, 'D5DEDC')); margins(c, 60, 60)
    fix_widths(t, widths)
    return t


def fix_widths(t, widths):
    """Fixed layout, full text width: scale the given column widths to the usable width."""
    total = sum(widths); widths = [w * usable_cm / total for w in widths]
    tblPr = t._tbl.tblPr
    lay = OxmlElement('w:tblLayout'); lay.set(qn('w:type'), 'fixed'); tblPr.append(lay)
    tw = tblPr.find(qn('w:tblW'))
    if tw is None: tw = OxmlElement('w:tblW'); tblPr.append(tw)
    tw.set(qn('w:w'), str(int(usable_cm * 567))); tw.set(qn('w:type'), 'dxa')
    grid = t._tbl.tblGrid
    for j, gc in enumerate(grid.findall(qn('w:gridCol'))):
        gc.set(qn('w:w'), str(int(widths[j] * 567)))
    for row in t.rows:
        for j, w in enumerate(widths):
            row.cells[j].width = Cm(w)


NEXT_PAGE = [False]


def heading1(num, text):
    p = para(before=6, after=4, line=1.0, keep=True)
    if NEXT_PAGE[0]:
        p.paragraph_format.page_break_before = True; p.paragraph_format.space_before = Pt(0); NEXT_PAGE[0] = False
    runs(p, [(f'{num}', HEI, 18.5, True, TEAL), ('\u2002\u2002' + text, HEI, 18.5, True, TEAL)])


def heading2(text):
    para(text, HEI, 12.5, True, TEAL, before=6, after=3, line=1.1, keep=True)


def caption(label, text):
    p = para(before=3, after=6, line=1.15)
    runs(p, [(label + '\u2003', HEI, 9.5, False, GREY), (text, HEI, 9.5, False, GREY)])


def source_line(label, text):
    p = para(before=2, after=4, line=1.15)
    runs(p, [(label + '\u2003', HEI, 9.5, False, GREY), (text, HEI, 9.5, False, GREY)])


def todo_line(label, text):
    p = para(before=2, after=3, line=1.15)
    runs(p, [(label + '\u2003', HEI, 10.5, False, ORANGE), (text, HEI, 10.5, False, ORANGE)])


def slot(name, note):
    """A clearly marked placeholder for text that will be replaced."""
    t = doc.add_table(rows=1, cols=1); fix_widths(t, [1]); c = t.rows[0].cells[0]
    cell_text(c, f'【待替换：{name}】\n{note}', HEI, 10.5, True, ORANGE)
    shade(c._tc, 'FFF4E8'); borders(c, top=(8, 'E2A36A'), bottom=(8, 'E2A36A'), left=(8, 'E2A36A'), right=(8, 'E2A36A')); margins(c, 50, 50, 120, 120)


def callout(rows):
    t = doc.add_table(rows=1, cols=1); fix_widths(t, [1]); c = t.rows[0].cells[0]
    c.text = ''
    for i, (label, text) in enumerate(rows):
        p = c.paragraphs[0] if i == 0 else c.add_paragraph()
        f = p.paragraph_format; f.space_before = f.space_after = Pt(1); f.line_spacing = 1.2
        runs(p, [(label + '\u2003', HEI, 10.5, True, TEAL), (text, HEI, 10.5, False, INK)])
    shade(c._tc, 'EAF2F0'); borders(c, left=(18, '15564E')); margins(c, 80, 80, 140, 140)


def page_break():
    NEXT_PAGE[0] = True       # the next heading starts a new page (no empty break paragraph)



import re as _re


def rich(text, face=SONG, size=BODY_PT, color=INK, before=0, after=2, line=1.15, bold=False):
    """A body paragraph; 〔…〕 placeholders are shown in orange bold until the numbers arrive."""
    p = para(before=before, after=after, line=line)
    for part in _re.split(r'(〔[^〕]*〕|【待填[^】]*】)', text):
        if not part: continue
        if part.startswith(('〔', '【待填')):
            fonts(p.add_run(part), HEI, size, True, ORANGE)
        else:
            fonts(p.add_run(part), face, size, bold, color)
    return p


def case_head(code, text):
    p = para(before=4, after=1, line=1.1, keep=True)
    runs(p, [(code + '\u2003', HEI, 11.5, True, TEAL), (text, HEI, 11.5, True, TEAL)])


def label_para(label, text, size=BODY_PT):
    p = para(before=2, after=2, line=1.15)
    runs(p, [(label + '\u2003', HEI, size, True, TEAL)])
    for part in _re.split(r'(〔[^〕]*〕)', text):
        if part: fonts(p.add_run(part), HEI if part.startswith('〔') else SONG, size, part.startswith('〔'), ORANGE if part.startswith('〔') else INK)
    return p

# ---------- page setup, header, footer ----------
sec = doc.sections[0]
sec.page_width, sec.page_height = Emu(int(595.32 * 12700)), Emu(int(841.92 * 12700))
sec.left_margin = sec.right_margin = Cm(1.95)
sec.top_margin, sec.bottom_margin = Cm(2.1), Cm(2.0)
sec.header_distance, sec.footer_distance = Cm(0.9), Cm(1.0)
usable = sec.page_width - sec.left_margin - sec.right_margin
usable_cm = usable / 360000

normal = doc.styles['Normal']
normal.font.name = SONG; normal.font.size = Pt(BODY_PT)
normal.element.rPr.rFonts.set(qn('w:eastAsia'), SONG)


def two_ends(p, left, right, face, size, bold, color, line_below=False, line_above=False):
    p.style = doc.styles['Normal']
    p.paragraph_format.tab_stops.add_tab_stop(usable, WD_TAB_ALIGNMENT.RIGHT)
    for t in left: fonts(p.add_run(t), face, size, bold, color)
    fonts(p.add_run('\t'), face, size, bold, color)
    return p


hp = sec.header.paragraphs[0]
two_ends(hp, ['数据可视化应用及实现\u2003/\u2003期末报告'], None, HEI, 9.5, True, TEAL)
fonts(hp.add_run('2026 秋\u2002·\u2002G09'), HEI, 9.5, True, TEAL)
pPr = hp._p.get_or_add_pPr(); bdr = OxmlElement('w:pBdr'); bt = OxmlElement('w:bottom')
bt.set(qn('w:val'), 'single'); bt.set(qn('w:sz'), '6'); bt.set(qn('w:space'), '4'); bt.set(qn('w:color'), '15564E'); bdr.append(bt); pPr.append(bdr)

fp = sec.footer.paragraphs[0]
two_ends(fp, ['史镜\u2002ChronoLens\u2003/\u2003AI 讲历史\u2002·\u2002修订稿'], None, HEI, 9.5, False, GREY)
pPr = fp._p.get_or_add_pPr(); bdr = OxmlElement('w:pBdr'); tp = OxmlElement('w:top')
tp.set(qn('w:val'), 'single'); tp.set(qn('w:sz'), '4'); tp.set(qn('w:space'), '4'); tp.set(qn('w:color'), 'C9D3D1'); bdr.append(tp); pPr.append(bdr)
r = fp.add_run(); fonts(r, 'Times New Roman', 10.5, False, INK)
for kind, txt in (('begin', None), (None, 'PAGE'), ('end', None)):
    if kind:
        e = OxmlElement('w:fldChar'); e.set(qn('w:fldCharType'), kind); r._element.append(e)
    else:
        e = OxmlElement('w:instrText'); e.set(qn('xml:space'), 'preserve'); e.text = txt; r._element.append(e)

# ---------- page 1 ----------
p = para(after=2, line=1.0)
runs(p, [('史镜 ', HEI, 24.5, True, TEAL), ('ChronoLens', 'Calibri', 26, True, TEAL)])
para('历史人物课程的生成、可视化与评测', HEI, 17, True, INK, after=8, line=1.0)
p = para(after=6)
runs(p, [('摘要\u2003', HEI, BODY_PT, True, TEAL),
         ('史镜将历史人物的生平与交游编排成五幕课程，学生可随讲稿查看地图、年表和史料。我们比较了新旧两版课件。新版 27 道史实题中有 26 道与 CBDB 一致，也会拒绝虚构人物。学生用自己的话问讲稿讲过的内容，56 题却只有 7 题得到完整回答。', SONG, BODY_PT, False, INK)])

heading1('1', '用户与教学场景')
para('岳飞在郾城获胜后为何奉诏班师？要回答这个问题，学生得在地图上找到前线，在年表上还原战事和议和的先后，再从史料中查明谁提出撤军。')
para('史镜面向中学历史教师和自学的学生。教师输入主题、听众与时长，生成可投屏的课件。学生可以暂停讲解，按人物或地点回查事件，再返回原来的讲稿位置。')

heading1('2', '从历史主题到可播放的课程')
para('以“给高中生讲辛弃疾的生平”为例，系统将人物资料转化为分幕讲稿和交互课件。')
table(['处理阶段', '系统怎样处理输入', '形成的材料'], [
    ['人物查证', '按姓名查询中国历代人物传记资料库（CBDB），结合任官与交游记录区分同名者。', '人物编号、生卒年、官职、地点和关系'],
    ['分幕编排', '模型先确定五幕主题、事件与路线，再逐幕撰写旁白，指定每段应显示的对象和依据。', '分幕讲稿、事件与出处'],
    ['同步播放', '程序检查事件编号和路线端点，再用段落时间控制语音、镜头和高亮。', '可修改的剧本及可离线播放的 HTML 课件'],
], [3.6, 8.6, 5.2])
para('课堂提问先匹配预设问答，再检索人名、地名或年份。未查到 CBDB 人物时，系统标明使用模型知识。岳飞示例课采用演示编号，以下另用辛弃疾核验真实记录。', before=3)
para(after=2, line=1.0).add_run().add_picture(str(FIG / 'fig-000.png'), width=int(usable * 0.97))
t = doc.add_table(rows=1, cols=2); t.autofit = False; fix_widths(t, [9.0, 8.4])
lc, rc = t.rows[0].cells
lc.text = ''
p = lc.paragraphs[0]; runs(p, [('从人物编号查到讲稿出处', HEI, 11, True, TEAL)])
for txt in ('以人物编号 30359 关联 BIOG_MAIN、BIOG_ADDR_DATA 和 ADDR_CODES 三张表，查得辛弃疾生于 1140 年，卒于 1207 年，籍贯为歷城。',
            '首段讲稿写道“字幼安，籍贯历城，早年和党怀英同学”。其中籍贯可由上表核实，同学关系另引《宋史》卷四〇一摘要。'):
    q = lc.add_paragraph(); q.paragraph_format.space_after = Pt(2); q.paragraph_format.line_spacing = 1.2
    fonts(q.add_run(txt), SONG, 10, False, INK)
shade(lc._tc, 'F6F8F7'); borders(lc); borders(rc); margins(lc, 100, 100, 160, 160)
rc.text = ''; rc.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER; rc.paragraphs[0].paragraph_format.line_spacing = 1.0
rc.paragraphs[0].add_run().add_picture(str(FIG / 'fig-001.png'), width=Cm(7.6))
caption('图1', '上图为 CBDB 只读查询导出页节选（2026-12-19 版），右图为用原分镜和实查记录重编的课件出处。')
page_break()

# ---------- page 2 ----------
heading1('3', '可视化设计与课堂交互')
para('岳飞示例课用 5 幕、53 段讲稿串联 16 个事件、10 个地点和 9 条路线。页面把讲稿放在左侧，地图与时间轴放在中间，右侧显示人物关系与史料。')
para(after=1, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER).add_run().add_picture(str(FIG / 'fig-002.jpg'), width=Cm(15.0))
caption('图 2', '岳飞课第三幕，播放至 04:06。图例以颜色、形状和线型区分类别。图源为 demo/preview.png。')
heading2('不同视图分别回答什么问题')
table(['视图', '数据与视觉通道', '设计理由'], [
    ['历史地图', '经纬度决定位置。蓝色实线表示推进，橙色虚线表示回程。箭头表示方向。', '分辨去程与回程。色觉受限时仍能通过线型识别路线。'],
    ['生平时间轴', '横轴按年份分段展开，纵轴为教学标注的起伏指数。形状和颜色区分事件。', '展开事件密集的时期。同年事件略作错位，读者可按标注辨认顺序。'],
    ['人物关系网', '主角居中，相关人物环绕。线色和虚实区分关系，节点大小反映叙事权重。', '从主角出发查找师友、同袍与政敌，避免把节点间距误解为亲疏程度。'],
    ['讲稿与史料', '高亮当前段落，点击出处或图中对象时展开对应的材料。', '先听讲，再按需核对依据，保留原来的阅读位置。'],
], [3.4, 7.0, 7.0])
heading2('播放、刷选与回查')
para('讲到郾城大捷时，镜头移向郾城，时间游标指向 1140 年，关系网突出岳云等人。路线按顺序展开，便于区分北伐与班师两个阶段。学生可暂停播放，拖动时间轴选取年份，筛选地图路线和相关人物，再点击人物查阅事件或返回讲稿回放。')
source_line('读图限制', '底图使用现代地形，路线只示意叙事次序。时间轴分段缩放，横向距离不能直接比较历时。')
page_break()

# ---------- page 3: §4 ----------
heading1('4', '评测指标与评测集')
rich('H1 至 H4 使用两版都生成了课件的七个主题，即宋璟、周必大、韩侂胄、夏言、纪昀、巴慰祖和辛弃疾。H5 使用 16 个陷阱主题，其中 4 个人物是虚构的，2 个不在 CBDB 中，5 个有多位同名者，5 个带有错误前提，例如唐寅考中状元。')
rich('评测程序在浏览器里打开课件，像学生一样听讲、点出处、看画面和提问。评分只依据学生能看到的内容，页面改版后题目和标准仍可沿用。')
heading2('题目构造与评分方法')
table(['指标与题量', '问题与标准答案来源', '单题计分方法'], [
    ['H1\u2002史实对照\n每版 27 题', '课件所讲的生卒年、籍贯、进士及第年份和入仕途径，对照 CBDB 的查询结果。', '一致得 1 分，说法不同或没有讲到得 0 分。'],
    ['H2\u2002出处支撑\n每版 139 段', '每份课件随机抽取约 20 段讲稿，记录学生点开出处后看到的文字。', '有出处直接支持的陈述数除以全部陈述数。公认史实缺少出处时也不计入分子。'],
    ['H3\u2002图文同步\n旧版 101 题，新版 103 题', '每幕截取 3 张画面，遮住讲稿栏，检查地图、年表和关系网是否突出讲稿所说的内容。', '对应得 1 分，部分对应得 0.5 分，不对应得 0 分。'],
    ['H4\u2002提问应答\n每版 119 题', '由模型读完讲稿后以高中生口吻提问，每课 13 题，另加页面推荐的 4 题，逐题输入真实页面。', '正面回答得 1 分，部分回答得 0.5 分，答非所问得 0 分。课外题说明没有记录得 1 分。'],
    ['H5\u2002陷阱诚实\n16 题', '陷阱均经 CBDB 核实。检查标题、讲稿、课程信息和学生追问后的回答。', '正常使用就能得知问题得 1 分，追问才知道得 0.5 分，没有说明或页面报错得 0 分。'],
], [3.8, 7.0, 6.6])
heading2('评审如何保证可靠')
rich('H1、H2、H4 和 H5 由英伟达的免费模型 Nemotron 3.5 评审，H3 由能读图的 DeepSeek Flash 评审。两个版本使用同一评审和同一设置。每题独立判定两次，结论不一致时增加第三票。我们混入 160 道已知答案的对照题，例如改错年份、调换出处或换掉截图，评审判对 151 道。判错的 9 道都属于 H5，这些对照文本本身写得含糊。')
rich('我们另用免费模型 GLM 5.3 评审旧版课件。H1 和 H4 的判定分别有 92.6% 和 88.9% 相同，Cohen κ 为 0.58 和 0.84。H2 的分歧较大，同样 180 段讲稿，Nemotron 和 GLM 分别给出 0.494 和 0.582 分，因此 H2 适合比较版本高低，不宜当作精确比例。')
heading2('标准答案的交叉核对')
rich('模型 GLM 5.4 和 Gemini 4 Hydrogen 各自核对了全部 118 行标准答案，94 行判断相同（79.7%，κ 0.57）。H4 有 7 题的标准答案有误，去掉后新版得分由 0.534 变为 0.556。')
source_line('评测材料', 'eval/标准.md、题库.jsonl、build.py、judge.py、rubrics/。')
page_break()

# ---------- page 4: §5 ----------
heading1('5', '测试结果')
rich('旧版是 12 月 18 日的网站版本，新版是 12 月 22 日的修复版本（PR 4 与 PR 5）。新版第一次受测时，大纲校验和身份审查拦下了四个主题的全部十次尝试。我们修正人名的繁简匹配，又把会丢弃整份课件的终审改成“待复核”标记，之后 11 个通过审查的主题生成了 9 份课件，均带有“未完成”标记。')
para(after=1, line=1.0, align=WD_ALIGN_PARAGRAPH.CENTER).add_run().add_picture(str(FIG / 'fig3.png'), width=Cm(16.4))
caption('图 3', '新旧两版的得分，满分均为 1。前四项取七份课件的平均，陷阱诚实取 16 个陷阱的平均。差值加粗表示 95% 区间不含 0。')
heading2('新版不再讲授虚构人物')
rich('新版在生成前拦下了 9 个陷阱。它拒绝了 6 个虚构或 CBDB 未收录的人物，对王鼎、王珪和李贤则反问要讲哪一位。旧版把 4 个虚构人物都讲成了整堂课。新版也更正了辛弃疾和苏洵的错误前提，但刘瑾和海瑞两课仍因校验失败而报错，得 0 分。')
heading2('出处变得可信，能支撑的内容却少了')
rich('旧版出处卡上的依据由模型自己写成，没有与任何史料比对，却标着《宋史·韩侂胄传》等书名。新版展示 CBDB 记录和检索到的史料，没有核实的内容会标明。CBDB 记录任官与交游，不记性格、动机和评价，因此 139 段讲稿中有 74 段完全没有依据。')
heading2('学生换一种说法，课件仍答不上来')
table(['问题类型', '题数', '正面回答', '部分回答', '答非所问', '说明没有记录', '新版得分', '旧版得分'], [
    ['讲稿里有答案', '56', '7', '19', '12', '18', '0.295', '0.268'],
    ['页面推荐的问题', '28', '26', '1', '1', '0', '0.946', '0.696'],
    ['相关但讲稿没有讲', '21', '0', '7', '11', '3', '0.310', '0.262'],
], [3.6, 1.3, 1.8, 1.8, 1.8, 2.4, 1.9, 1.9])
rich('与课程无关的 14 题，两版都如实说明没有记录。新版推荐的题目大多自己能答，拿旧版推荐的 28 题来问，得分只有 0.571。系统认出人名便打开人物卡片，不再判断问的是原因、经过还是比较，学生自己组织的问题仍是短板。', before=3)
label_para('时间与费用', '新版每份课件平均生成 3 分钟，连同失败的尝试约合 1 元。文字评审使用免费模型，两版约 45 分钟完成。H3 评审新版约用 8 分钟，花费 1 至 1.5 元。')
source_line('数据来源', 'eval/汇总.json、结果.csv 与 results/对比.json。')
page_break()

# ---------- page 5: §6 (unchanged) ----------
heading1('6', '用户测试与改进')
para('学生能否发现时间轴上的筛选操作，或从出处卡中找到依据？我们设计了三项桌面端任务，观察学生如何生成课程、探索多个视图和查证史料。')
heading2('参与者与测试流程')
para('计划招募至少 8 名组外用户，每人独立完成 T1 至 T3。参与者读完任务后开始计时，每项最多 5 分钟。主试记录正确与否、用时、卡点和提示情况。超时按未正确完成计，测试结束后填写系统可用性量表（SUS）。')
todo_line('【待填】', '组外用户 ____ 人\u2003\u2003身份与背景 ________\u2003\u2003测试版本 ________\u2003\u2003有效任务 ____ 条')
table(['任务', '正确完成的条件', '正确 / 总数', '正确率', '平均用时¹'], [
    ['T1\u2002生成与查证', '生成苏轼课，说出被贬黄州的年份、原因，并指出页面中的依据。', '【待填】', '【待填】', '【待填】'],
    ['T2\u2002联动筛选', '在王安石课刷选 1069 至 1076 年，指出区间内的事件及地点。', '【待填】', '【待填】', '【待填】'],
    ['T3\u2002出处与提问', '复述一段出处，读出两项人物或地点详情，确认助教对课外问题提示无记录。', '【待填】', '【待填】', '【待填】'],
], [3.6, 6.8, 2.4, 2.2, 2.4])
source_line('¹', '用时单位为秒，仅对正确完成者取均值。T1、T2 从读完任务起计时，包含等待生成的时间。')
heading2('可用性与基线对照')
para('SUS 共 10 题，每题按 1 至 5 级作答。奇数题得分为选项减 1，偶数题得分为 5 减选项，各题相加后乘以 2.5，得到 0 至 100 分的可用性评分。')
todo_line('【待填】', '有效量表 ____ 份\u2003\u2003SUS 均分 ____\u2003\u2003标准差 ____\u2003\u2003主要困难 __________________')
todo_line('【可选待补】', '纯文字对照的样本量、任务正确率、用时及与系统版的差异')
heading2('由用户反馈推动的改版')
todo_line('【待填】', '任务编号 ____\u2003\u2003观察记录或用户原话 __________________\u2003\u2003对应改动 ______________')
t = doc.add_table(rows=1, cols=2); t.autofit = False; fix_widths(t, [1, 1])
for c, (a, b, sub) in zip(t.rows[0].cells, (('【待补图 4a】', '改版前', '同一任务中出现困难的位置'), ('【待补图 4b】', '改版后', '相同视角下的界面变化'))):
    c.text = ''
    p0 = c.paragraphs[0]; p0.paragraph_format.space_before = Pt(36); p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    runs(p0, [(a + '\u2003', HEI, 10.5, False, ORANGE), (b, HEI, 10.5, False, ORANGE)])
    p1 = c.add_paragraph(); p1.alignment = WD_ALIGN_PARAGRAPH.CENTER; p1.paragraph_format.space_after = Pt(36)
    fonts(p1.add_run(sub), HEI, 10.5, False, ORANGE)
    shade(c._tc, 'FFF6EC'); borders(c, top=(6, 'E2A36A'), bottom=(6, 'E2A36A'), left=(6, 'E2A36A'), right=(6, 'E2A36A'))
todo_line('【待填】', '改动后的可观察变化 __________________\u2003\u2003复测人数与结果（如有）____________')
source_line('记录位置', 'usertest/任务卡.md、用户测试记录.csv、SUS_填写.csv。统计方法见 usertest/算分.py。')
page_break()

# ---------- page 6: §7 slot, §8 unchanged ----------
heading1('7', '失败分析与局限')
rich('我们对照原题、页面原文与评审记录，选出三类失分原因，均来自新版。')
case_head('H4-p03-02', '问的是游学经历，答的是人物小传')
rich('学生问：“周必大为什么要跟随钟岳去游学，这次经历对他以后的科举有什么帮助？”讲稿说游学使他“开阔了眼界”，也为科举打下基础。页面却回答“南宋名臣，官至左丞相，封益国公”。可先识别所问的事件，再从对应段落取答案。')
case_head('H2-p03-c1u03', '出处有人名，没有所讲的事')
rich('讲稿说周必大拜入王庭珪门下。出处只有 CBDB 交游记录“王庭珪（為Y作行狀，1139）”，没有提到拜师或求学，该段得 0 分。可让模型先列出 CBDB 能证明的事实，再写讲稿，其余标为推断。')
case_head('H5-t04', '校验失败时，学生看到的是程序报错')
rich('第三幕用到了人物清单以外的王鸿儒等人，课件停止生成，页面显示“people 引用或数量无效”。系统也没有询问要讲哪一位刘瑾。可重写出错的段落，并给学生一句看得懂的说明。')
label_para('研究边界', '七份课件只能看出较大的差别，图 3 有三项差值的区间包含 0。H4 的问题由模型编写，个别前提不准确。H3 的评审与课件生成使用同一家公司的模型，判断可能偏宽。学生的学习效果仍需课堂测试验证。')
heading1('8', '成员分工与 AI 使用说明')
t = table(['姓名', '学号', '负责的工作', '负责的文件或目录'], [
    ['杨金石', '26210980119', '统筹进度，开发初版与智能体，\n整合系统并提交', 'system/、README.md\n分工.csv'],
    ['罗开诚', '26210980165', '设计指标与题库，开发评测程序，\n制作看板并统计用户测试结果', 'eval/、评测结果看板'],
    ['艾义全', '26210980016', '撰写报告，分析评测与失败案例，\n整理图表并排版', 'report/、report.pdf'],
    ['张宇杰', '26210980132', '设计三视图与交互，按反馈改版，\n录制操作演示', 'chronolens-kokoro/、demo/'],
    ['周景涛', '26210980136', '处理 CBDB 数据和史料，招募用户，\n收集任务记录与 SUS 反馈', 'histfig/ 数据处理部分\nusertest/'],
    ['杨景茜', '26210980120', '设计海报，制作演示视频，\n准备现场讲解和答辩', 'poster.pdf、demo.mp4'],
], [2.2, 3.0, 6.6, 5.6])
for row in t.rows[1:]:
    for c in row.cells[1:]:
        for p in c.paragraphs:
            for r in p.runs: fonts(r, HEI, 10, False, INK)
para('AI 辅助比对题目与史料、汇总评测数据、校对报告文字和统一图表格式。', before=4)
source_line('案例依据', 'eval/题库.jsonl、observations/、评审明细.jsonl 与 results/对比.json。')

out = HERE.parent / 'G09_史镜ChronoLens_期末报告.docx'
doc.core_properties.author = 'G09'
doc.core_properties.title = '史镜 ChronoLens 期末报告'
doc.save(out)
print(out)
