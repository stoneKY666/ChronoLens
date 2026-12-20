"""Chinese classroom narration metrics. Punctuation counts as pauses, not syllables."""
from collections import Counter
import json
import re
from difflib import SequenceMatcher

AUDIT_WORDS = ("CBDB","数据库","核对","参考资料","现有证据","无法证明","无法考证","需要说明",
               "现有资料","未记载","资料库","证据不足","资料有限","无法核实","缺乏记载")


def count(text):
    return sum(c.isalnum() for c in text)


def jargon(text):
    return {w:n for w in AUDIT_WORDS if (n:=text.upper().count(w))}


def fits(text):
    return 30 <= count(text) <= len(text.strip()) <= 42 and not jargon(text)


def measure(groups, minutes=10):
    texts = [r["text"] for group in groups for r in group]
    spoken = [count(t) for t in texts]
    lengths = [sum(count(row["text"]) for row in g) for g in groups]
    n = sum(spoken)
    sec = n*60/190
    words = Counter()
    for t in texts:
        words.update(jargon(t))
    return dict(spoken=n, display=sum(map(len,texts)), acts=lengths, segments=len(texts),
                minimum=min(spoken,default=0), maximum=max(spoken,default=0),
                mean=round(n/max(len(texts),1),2), defensive=dict(words),
                seconds190=round(sec,2), withPauses=[round(sec*k,2) for k in (1.10,1.15)],
                requiredCpm=round(n/max(minutes*.9,.01),2))


def errors(groups, minutes):
    stats = measure(groups, minutes)
    issues = []
    if minutes == 10:
        if not 1700 <= stats["spoken"] <= 1950:
            issues.append(f'净口播{stats["spoken"]}字，要求1700～1950字')
        for i,n in enumerate(stats["acts"],1):
            if not 340 <= n <= 400:
                issues.append(f"第{i}幕净口播{n}字，要求340～400字")
    if not 180 <= stats["requiredCpm"] <= 200:
        issues.append(f'按九成净口播时间需{stats["requiredCpm"]}字/分钟，请调整时长或篇幅')
    return issues


def repair(groups, intro, ask, check):
    """Bounded edits of text only. Choose whole alternatives with an act-level length budget."""
    rows = [s for group in groups for s in group]
    choices = [[s["text"]] for s in rows]
    for attempt in range(2):
        tasks = {}
        offset = 0
        for group in groups:
            total = sum(count(r["text"]) for r in group)
            target = 35 if len(group)==10 else 32
            gap = 345-total if total<340 or total>356 else 0
            for j in sorted(range(len(group)),key=lambda j:count(group[j]["text"]),reverse=gap<0):
                i = j+offset
                t = rows[i]["text"]
                if not fits(t) or (not attempt and (group[j].get("flags") and not group[j]["basis"].startswith("E") or (intro and i==0) or
                    re.search("猜忌|信任由来|为他日后|表明|可见|越来越|说明|打下基础|战略|心系|酝酿|意味着|显示|关键一步|可见|表面|权力中心", t))) or (gap and (target-count(t))*gap>0):
                    tasks[str(i+1)] = [t,rows[i]["rawFact"],target]
                    gap = (max if gap>0 else min)(0,gap-target+count(t)) if gap else 0
            offset += len(group)
        if not tasks:
            break
        for start in range(0,len(tasks),16):
            batch = dict(list(tasks.items())[start:start+16])
            prompt = ("编写课堂旁白。输入为段号对应的[原句,证据,目标汉字数]。原句可能不实，只讲证据支持的内容，"
                      "删掉无依据的年份、推测、评价、心理和因果。贴合本段主题，不重复，不播报来源和证据限制。"
                      "输出JSON，每个段号对应四个字符串组成的数组[前句短版,前句长版,后句短版,后句长版]。"
                      "前句讲清事实，后句讲相关变化或引导学生辨认人物、对照事件。前后内容不能重复。"
                      "短版各约15个汉字，长版各约22个汉字，每句都带句末标点。任选一个前句和一个后句都能连成通顺的一段。"
                      "长度示例：[\"同学们，把目光移到地图的右上角。\",\"同学们，先把目光移到这张地图的右上角。\","
                      "\"你能找到这一幕提到的两座城吗？\",\"沿着河道看一看，你能找到刚才提到的两座城吗？\"]，请勿照抄。"
                      + ("第1段两个前句均用此原话，两个后句分别约"+str(max(5,34-count(intro)))+"和"+str(max(6,38-count(intro)))+"字："+intro if intro and "1" in batch else "")
                      + ("上一轮字数不达标，长版请充分展开事实，短版要精练。" if attempt else "")
                      + json.dumps(batch,ensure_ascii=False))
            result = ask(prompt)
            if not isinstance(result,dict):
                continue
            for k in batch:
                options = result.get(k,[])
                if not isinstance(options,list) or len(options)!=4 or not all(isinstance(x,str) for x in options):
                    continue
                pairs = [a.strip()+b.strip() for a in options[:2] for b in options[2:] if a.strip() and b.strip()]
                for text in pairs:
                    if not isinstance(text,str) or not fits(text.strip()):
                        continue
                    text = text.strip()
                    if intro and ((k=="1" and not text.startswith(intro)) or (k!="1" and intro in text)):
                        continue
                    try:
                        check(text.removeprefix(intro) if k=="1" else text)
                    except ValueError:
                        continue
                    choices[int(k)-1].append(text)
        offset = 0
        for group in groups:
            choices_for_group = []
            for j in range(len(group)):
                options = choices[offset+j]
                candidates = [t for t in options[1:] if fits(t)]
                if fits(options[0]) and not (candidates and (group[j].get("flags") or (offset+j==0 and intro))):
                    candidates.append(options[0])
                choices_for_group.append(candidates or options[:1])
            select(group, choices_for_group, 343, [c[0] for c in choices[offset:offset+len(group)]])
            offset += len(group)


def select(group, choices, goal, originals, *, diverse=False):
    """Select complete utterances, never truncate a sentence or concatenate padding."""
    states = {0:(0,[])}
    target = 345/max(1,len(group))
    for original,candidates in zip(originals,choices,strict=True):
        next_states = {}
        for n,(cost,seq) in states.items():
            for t in candidates:
                m = count(t)
                score = cost+abs(m-target)+(t!=original)*2
                if diverse:
                    score += 1000*(t in seq)
                    score += sum(28 for prev in seq[-3:] if overlap(prev,t)>.42)
                    score += 6*int(t.endswith("？") and bool(seq) and seq[-1].endswith("？"))
                if n+m not in next_states or score<next_states[n+m][0]:
                    next_states[n+m] = (score,seq+[t])
        states = next_states

    if diverse:
        best = min(states,key=lambda n:states[n][0]+abs(n-goal)*3+max(0,340-n,n-350)*90)
    else:
        best = min(states,key=lambda n:(not 340<=n<=360,abs(n-goal),states[n][0]))
    for row,t in zip(group,states[best][1]):
        row["text"] = t


def grams(t):
    t = "".join(c for c in t if c.isalnum())
    return {t[i:i+4] for i in range(len(t)-3)}


def overlap(a,b):
    x,y = grams(a),grams(b)
    return len(x & y)/max(1,min(len(x),len(y)))


def repetitive(t):
    clauses = [x for x in re.split("[，。！？、；：]",t) if count(x)>=6]
    return any(overlap(a,b)>.63 or SequenceMatcher(None,a,b).ratio()>.78
               for i,a in enumerate(clauses) for b in clauses[i+1:])


def revise(groups, intro, avoid, supported, ask, check, risks, alternatives):
    """Optional evidence-only rewrite. The rejected prose is excluded to avoid anchoring."""
    seen = set()
    avoid = [term.rstrip("后前时了的") or term for term in avoid]
    offset = 0
    for group in groups:
        total = sum(count(r["text"]) for r in group)
        bad = set()
        for j,row in enumerate(group):
            number = str(offset+j+1)
            t = row["text"]
            if (row["flags"] or not supported[number] or not fits(t) or number=="1" or repetitive(t) or (j and row["rawFact"]==group[j-1]["rawFact"]) or
                    re.search("表明|才能|更近|打下|伏笔|意味|开始接近|地位上升|清楚|可见|更宽|视野|重镇|显出|重用|有利于|皇室|屏障|逐步掌握|更有|深知|猜忌|权力|由来已久|接近皇权|对他.*信任|奠基|关键|心系|酝酿|因此|更具|不小|说明|依赖|当时已",t)
                    or any(token[-2:] in t for token in avoid)):
                bad.add(j)
        if not bad and 340<=total<=350:
            offset += len(group)
            continue
        tasks = {str(offset+j+1):r["rawFact"] for j,r in enumerate(group)
                 if not r["basis"].startswith("E")}
        if not tasks:
            offset += len(group)
            continue
        prompt = ("你是一位讲故事的历史老师。下面是每段对应的讲课素材，不许沿用原话，不要把出处、编号或"
                  "‘材料’‘传记’‘记载’‘依据’这些词讲给学生。只能用该段史实。禁止额外补充地点、年份、"
                  "原因、心理、评价、地位、战略、成败等。仅有任命信息就对比职务。"
                  "相邻段史实相同时请把事情分开讲，各段只展开其中不同的一点，前后衔接，不可每段重复整件事。"
                  "减少设问，讲清谁做了什么。请确保语言流畅。"
                  "每个段号输出四个字符串：[前句短版,前句长版,后句短版,后句长版]。"
                  "先讲前句再讲后句，前后讲解不同内容，长短版可互换。只输出JSON，键为段号，值为四个字符串的数组。"
                  "每个短句约十五个汉字，每个长句约二十三个汉字。每句都带标点。"
                  "示例：[\"大家看地图上方的这两座城市。\",\"同学们，先请大家在这张地图的上方找出这两座城。\","
                  "\"刚才那件事发生在哪一座城呢？\",\"回想我们刚才讲的这件事，它究竟发生在哪一座城呢？\"]。"
                  + ("首段两个前句都必须原样用这句，后句分别写12和16字，介绍姓名和家乡："+intro if intro and not offset else "")
                  + ("禁止在首段以外再提及这些说法涉及的问题："+str(avoid) if avoid else "")
                  + json.dumps(tasks,ensure_ascii=False))
        results = ask(prompt)
        # Offer whole sentences too. Long and short versions of paired clauses can overlap.
        variants = ask("请把这些简略的史实扩写成好听、连贯的课堂教学。只说输入中本段确有的事实，不加年份、动机、因果或评价。"
                       "相邻段资料相同时切换教学视角，每段只展开一层。每个段号写三个不同版本，每个版本均包含两句完整的话。"
                       "版本一先提一个具体问题再用本段事实回答。版本二先讲一件事，再引导学生从地图或关系图观察具体人物或地点。"
                       "版本三用自然的课堂口语讲清两个细节。不要念材料或用‘据记载’等书面措辞。"
                       "例如长度：‘当时是谁把这个消息送到京城的呢？咱们顺着这条线索，就能找到刚才那位使者。’"
                       "每个版本两句话共约四十个汉字。务必充分展开，单个版本少于三十三个汉字就无法使用。"
                       "只返回 JSON 对象，键为段号，值为三个完整版本的字符串数组。"
                       + ("首段三个版本都必须原样以这句话开头，接着介绍人物，后半段要写足十八个字："+intro if intro and not offset else "")
                       + ("首段以外禁止再提及这些说法："+str(avoid) if avoid else "")
                       + json.dumps(tasks,ensure_ascii=False))
        choices = []
        for j,row in enumerate(group):
            key = str(offset+j+1)
            options = results.get(key,[]) if isinstance(results,dict) and key in tasks else []
            candidates = []
            if isinstance(options,list) and len(options)==4 and all(isinstance(x,str) for x in options):
                options = [a.strip()+b.strip() for a in options[:2] for b in options[2:]
                           if a.strip() and b.strip() and overlap(a,b)<.33]
            else:
                options = []
            if isinstance(variants,dict) and isinstance(variants.get(key),list):
                options = variants[key]+options
            for t in options:
                if not isinstance(t,str) or not fits(t.strip()):
                    continue
                t = t.strip()
                if t in seen or repetitive(t) or t==row["rawFact"]:
                    continue
                if key=="1" and intro and not t.startswith(intro):
                    continue
                rest = t.removeprefix(intro) if key=="1" else t
                if re.search("材料|传记|记载|依据|史料|资料|史书|文献|动机|心理|无从考",rest):
                    continue
                if any(term[-2:] in rest for term in avoid) or (intro and intro in rest):
                    continue
                try:
                    check(rest)
                except ValueError:
                    continue
                if any(f.startswith(("年份","待核实")) for f in risks(rest,row["rawFact"])):
                    continue
                candidates.append(t)
            if (j not in bad and fits(row["text"]) and row["text"] not in seen
                    and not repetitive(row["text"])) or not candidates:
                candidates.append(row["text"])
            choices.append(candidates)
        for j, options in enumerate(choices):
            alternatives[offset+j] = options
        select(group, choices, 341, [r["text"] for r in group], diverse=True)
        seen.update(r["text"] for r in group)
        offset += len(group)


def final_pass(groups, intro, avoid, supported, ask, check, risks):
    """One small batch of high-risk segments. Reject alternatives that add dates or repeat."""
    rows = [r for group in groups for r in group]
    seen = set()
    terms = [(t.rstrip("前后时了的") or t)[-2:] for t in avoid]
    priorities = []
    for i,row in enumerate(rows,1):
        t = row["text"]
        risk = risks(t,row["rawFact"])
        if not row["basis"].startswith("E"):
            if t in seen or any(f.startswith("年份") for f in risk) or (i==1 and intro and avoid):
                priorities.append((0,i))
            elif not supported[str(i)]:
                priorities.append((1,i))
            elif (risk or repetitive(t) or (i>1 and overlap(rows[i-2]["text"],t)>.48)
                  or re.search("心思|心理|信任变化|权势|相隔|处理地方|持续了|这一步让|这八个人|未获采纳|亲临|顶峰",t)):
                priorities.append((2,i))
        seen.add(t)
    tasks = {str(i):rows[i-1]["rawFact"] for _,i in sorted(priorities)[:16]}
    if not tasks:
        return False
    prompt = ("历史课终审。输入是段号和唯一可用的史实。每段按自己的依据重写完整讲稿，请勿跨段借用史实。"
              "禁止脑补年份、地点、职掌、动机、感受、影响、战略意义。任期只读给出的年份，不推算年数。"
              "避免念出数据库字段，问号表示时间不明，缺失的时间略去。不要把材料、资料、记载、核实之类说给学生。"
              "同一事实重复出现时请换切入点，拆开讲，前后有衔接。"
              "每个段号写三种可独立使用的口语版本，每种两句共约35个汉字，最少30个汉字，含标点不超过42字。"
              "一个用具体的问题和答案讲清事实，一个用自然的课堂讲述，一个用人物关系或时间变化引导观察。"
              "只输出JSON，段号为键，值是三个完整候选字符串组成的数组。"
              + ("第1段三个版本都逐字用这句开头，不得省略，后面只用15至18个字交代字号籍贯等："+intro if intro and "1" in tasks else "")
              + ("开场后不得再提这些词："+str(terms) if terms else "")
              + json.dumps(tasks,ensure_ascii=False))
    result = ask(prompt)
    if not isinstance(result,dict):
        return False
    before = [r["text"] for r in rows]
    offset = 0
    addressed = False
    for group in groups:
        choices = []
        for j,row in enumerate(group):
            key = str(offset+j+1)
            options = result.get(key) if key in tasks else None
            valid = []
            for t in options if isinstance(options,list) else []:
                if not isinstance(t, str):
                    continue
                t = t.strip()
                if intro and key!="1" and intro in t:
                    continue
                if key=="1" and (t.endswith("？") or (intro and not t.startswith(intro))):
                    continue
                # When a dated statement is unsupported, prefer an evidence-based
                # classroom question with its answer over retaining the wrong date.
                if (not addressed and 24<=count(t)<30 and "？" in t and t.endswith("。")
                        and any(f.startswith("年份") for f in risks(row["text"],row["rawFact"]))):
                    t = "同学们想一想，" + t
                if not fits(t) or t in seen or repetitive(t):
                    continue
                rest = t.removeprefix(intro) if key=="1" else t
                if any(x in rest for x in terms) or re.search("材料|资料|记载|核实|证据|史料|依据|某府|某州",rest):
                    continue
                try:
                    check(rest)
                except ValueError:
                    continue
                if not any(f.startswith(("年份","待核实")) for f in risks(rest,row["rawFact"])):
                    valid.append(t)
            if any(t.startswith("同学们想一想，") for t in valid):
                addressed = True
            if valid:
                seen.update(valid)
            choices.append(valid or [row["text"]])
        select(group,choices,341,[r["text"] for r in group],diverse=True)
        seen.update(r["text"] for r in group)
        offset += len(group)
    return before != [r["text"] for r in rows]

def reconcile(groups, alternatives, risks):
    """Remove ungrounded standalone date prefixes, then rebalance from prior valid options."""
    changed = False
    offset = 0
    seen = {r["text"] for g in groups for r in g}
    for group in groups:
        old = [r["text"] for r in group]
        choices = []
        for j,r in enumerate(group):
            text = r["text"]
            if any(f.startswith("年份无依据") for f in risks(text,r["rawFact"])):
                text = re.sub(r"^\d{3,4}年，", "", text)
            options = [text]
            if not r["flags"] and text==r["text"]:
                for t in alternatives.get(offset+j,[]):
                    if t not in seen and fits(t) and not risks(t,r["rawFact"]) and count(t)>count(text):
                        options.append(t)
            choices.append(options)
        if sum(count(c[0]) for c in choices)<340:
            select(group,choices,340,old,diverse=True)
            seen.update(r["text"] for r in group)
        else:
            for r,c in zip(group,choices):
                r["text"] = c[0]
        changed |= old != [r["text"] for r in group]
        offset += len(group)
    return changed
