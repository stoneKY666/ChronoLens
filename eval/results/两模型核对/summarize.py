#!/usr/bin/env python3
"""把两个模型的答复合成 eval/核对_两模型.csv 和本目录的 统计.json。在本目录运行。"""
import csv,json,collections,os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
it=json.load(open('items.json',encoding='utf-8')); D={x['id']:x for x in it}
src=list(csv.DictReader(open('../../核对.csv',encoding='utf-8-sig')))
M=[('z-ai/glm-5.4','answers_glm.jsonl','high'),('google/gemini-4-hydrogen','answers_gemini.jsonl','medium')]
A=[]; cost=[]
for m,f,e in M:
    rows=[json.loads(l) for l in open(f,encoding='utf-8')]
    cost.append(round(sum(r.get('cost') or 0 for r in rows),3)); A.append({r['id']:r for r in rows if r.get('verdict')})
a,b=A
head=['题号','核对内容','标准答案']+[x for m,_,_ in M for x in (m+' 判定',m+' 理由')]+['两模型是否一致']
out=[]
for r in src:
    i=r['题号']; assert i in a and i in b,i
    out.append([i,r['核对内容'],r['标准答案'],a[i]['verdict'],a[i]['reason'],b[i]['verdict'],b[i]['reason'],'一致' if a[i]['verdict']==b[i]['verdict'] else '不一致'])
with open('../../核对_两模型.csv','w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f,lineterminator='\n'); w.writerow(head); w.writerows(out)
def kappa(p):
    n=len(p); po=sum(x==y for x,y in p)/n; ca,cb=collections.Counter(x for x,_ in p),collections.Counter(y for _,y in p)
    pe=sum(ca[k]*cb[k] for k in ca)/n/n; return round((po-pe)/(1-pe),3) if pe<1 else None
P=[(r[3],r[5]) for r in out]; kinds=['h1','in_lesson','beyond_lesson','off_topic']
S={'行数':len(out),'模型':{m:{'effort':e,'判定':dict(collections.Counter(p[k] for p in P)),'已知错误的对照行':'%d/%d 判错'%(sum(A[k][x['id']]['verdict']=='错' for x in it if x['control']),sum(x['control'] for x in it)),'花费(美元)':cost[k]} for k,(m,_,e) in enumerate(M)},
 '一致':sum(x==y for x,y in P),'一致率':round(sum(x==y for x,y in P)/len(P),3),'Cohen κ':kappa(P),
 '两个都判对':sum(p==('对','对') for p in P),'两个都判错':[r[0] for r in out if (r[3],r[5])==('错','错')],
 '分类型':{k:{'行数':len(q),'一致':sum(x==y for x,y in q),'两个都判对':sum(x==y=='对' for x,y in q),'两个都判错':sum(x==y=='错' for x,y in q)} for k in kinds for q in [[(r[3],r[5]) for r in out if D[r[0]]['kind']==k]]}}
json.dump(S,open('统计.json','w',encoding='utf-8'),ensure_ascii=False,indent=1); print(json.dumps(S,ensure_ascii=False,indent=1))
print('一方判错:',[(r[0],r[3],r[5]) for r in out if '错' in (r[3],r[5]) and r[3]!=r[5]])
