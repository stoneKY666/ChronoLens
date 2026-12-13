import { useState } from "react";
import { ArrowLeft, RotateCcw } from "lucide-react";
import { person, postings } from "../../../data/person/岳飛.json";
import type { Act } from "../score/types";
import "./PostingAtlas.css";

const rows = postings.map(p => {
  const year = p.first && p.first >= person.birth && p.first <= person.death ? p.first : null;
  const place = p.places.find(v => v.lon != null && v.lat != null);
  const location = place ? [place.lon!.toFixed(2), place.lat!.toFixed(2)].join(",") : undefined;
  return { ...p, year, place, location };
});
const dated = rows.filter(r => r.year);
const start = Math.min(...dated.map(r => r.year!));
const end = Math.max(...dated.map(r => r.year!));
const years = Array.from({ length: end - start + 1 }, (_, i) => start + i);
const peak = Math.max(...years.map(y => dated.filter(r => r.year === y).length));

export function PostingAtlas({ acts, current, close, jump }: {
  acts: Act[]; current: number; close: () => void; jump: (i: number) => void;
}) {
  const [period, setPeriod] = useState("all");
  const [site, setSite] = useState<string | null>(null);
  const [selected, select] = useState<number | null>(null);
  const act = acts.find(a => a.id === period);
  const inPeriod = (y: number) => act ? y >= act.years[0] && y <= act.years[1] :
    period === "all" || Number(period) === y;
  const subset = period === "other" ? rows.filter(r => !r.year) : dated.filter(r => inPeriod(r.year!));
  const sites = new Map(subset.flatMap(r => r.location && r.place ? [[r.location, r.place] as const] : []));
  const visible = subset.filter(r => site === null || r.location === site);
  const focus = visible.find(r => r.posting_id === selected);
  function filter(next: string) {
    setPeriod(next);
    setSite(null);
    select(null);
  }
  return <section className="atlas" role="dialog" aria-label="任官图谱" aria-modal="true">
    <header>
      <button onClick={close}><ArrowLeft size={18}/>返回讲堂</button>
      <h2>岳飞任官图谱</h2>
      <span>CBDB · 人物 {person.person_id}</span>
      <button onClick={() => filter("all")}><RotateCcw size={16}/>重置</button>
    </header>
    <nav aria-label="任官起年">
      <button aria-pressed={period === "all"} onClick={() => filter("all")}>有效起年 {dated.length}</button>
      {acts.map((a,i) => <button key={a.id} aria-pressed={period === a.id}
        title={a.years.join(" 至 ") + " 年"} onClick={() => filter(a.id)}>
        {i+1} · {a.title}</button>)}
      <button aria-pressed={period === "other"} onClick={() => filter("other")}>起年待核 {rows.length - dated.length}</button>
    </nav>
    <div className="atlas-grid">
      <div className="atlas-map">
        <h3>任官地点 <small>有坐标 {visible.filter(r => r.place).length} / {visible.length} 条</small></h3>
        <div className="atlas-geo">
          {[...sites].map(([key,p]) => {
            const group = subset.filter(r => r.location === key);
            const names = [...new Set(group.map(r => r.place?.name))].join(" / ");
            return <button key={key} aria-pressed={(focus ? focus.location : site) === key}
              className={site && site !== key ? "faded" : ""}
              style={{left: (p.lon! - 110) / 12 * 100 + "%", top: (36 - p.lat!) / 9 * 100 + "%"}}
              title={names + " · " + group.length + " 条"}
              onClick={() => {select(null); setSite(site === key ? null : key);}}>
              <i/>{names}</button>;
          })}
          {!subset.some(r => r.place) && <p>本组没有可定位记录</p>}
        </div>
        <small>北向上 · 同址合并 · 现代地形与水系仅供定位</small>
      </div>
      <div className="atlas-panel">
        <h3>各年起任记录 <small>共 {rows.length} 条 · 有效起年且有坐标 {dated.filter(r => r.place).length} 条</small></h3>
        <div className="atlas-years">
          {years.map(y => {
            const group = dated.filter(r => r.year === y);
            const count = group.length;
            const located = group.filter(r => r.place).length;
            const active = focus ? focus.year === y : site ? visible.some(r => r.year === y) :
              period !== "all" && inPeriod(y);
            return <button key={y} aria-pressed={active} aria-label={y + " 年 " + count + " 条"}
              onClick={() => filter(period === String(y) ? "all" : String(y))}>
              <b>{count}</b>
              <i style={{height: 96 * count / peak}}><em style={{height: 96 * located / peak}}/></i>
              {y}
            </button>;
          })}
        </div>
        <div className="atlas-key"><span>有坐标</span><span>缺坐标</span>按起年计数 · 单位为条</div>
        <h3>{act?.title ?? (period === "other" ? "起年待核" : period === "all" ? "全部有效起年" : period + " 年")}
          {act && " · " + [...new Set(act.years)].join(" 至 ")} · {visible.length} 条
          {act && <button onClick={() => jump(acts.indexOf(act))}>回看第 {acts.indexOf(act)+1} 幕</button>}
        </h3>
        <div className="atlas-cols"><span>起年原值</span><span>官职</span><span>地名</span><span>任官编号</span></div>
        <div className="atlas-list" key={period + "-" + site}>
          {visible.map(r => <button className="atlas-cols" key={r.posting_id} aria-pressed={focus === r}
            onClick={() => select(focus === r ? null : r.posting_id)}>
            <span>{r.first ?? "空值"}</span><span>{r.office}</span>
            <span>{r.places[0]?.name ?? "未载"}{r.places.length && !r.place ? "（缺坐标）" : ""}</span>
            <span>{r.posting_id}</span></button>)}
          {!visible.length && <p>此时段未收录有效起任记录，不能据此推断未任官。</p>}
        </div>
      </div>
    </div>
    <footer>以任官编号为单位 · 起年限于 CBDB 所载生卒年 {person.birth} 至 {person.death} · 各幕按年份独立筛选，区间可重叠
      <button onClick={() => filter(acts[current].id)}>当前幕 · {acts[current].title}</button>
    </footer>
  </section>;
}
