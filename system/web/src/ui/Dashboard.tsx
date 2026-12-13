import { useEffect, useState } from "react";

type EvalData = {
  overall: number;
  model: string;
  cost_cny: number;
  metrics: Record<string, { score: number; n: number; fails: { qid: string; reason: string }[] }>;
};

const LABEL: Record<string, { name: string; hint: string }> = {
  M1: { name: "事实判定", hint: "年份/地点/官职/人物，真假各半" },
  M2: { name: "引用可追溯", hint: "50 条正例 · 22 条负例" },
  M3: { name: "编排与配图", hint: "四维量表，评落盘的课" },
  M4: { name: "中途问答", hint: "数值 8 · 比较 20 · 关系 8" },
};

export function Dashboard({ onClose }: { onClose: () => void }) {
  const [data, setData] = useState<EvalData | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    fetch("./data/eval.json")
      .then((r) => r.json())
      .then(setData)
      .catch((e) => setErr(String(e)));
  }, []);

  return (
    <div className="dash">
      <header className="dash__head">
        <div>
          <h2>评测看板</h2>
          <p>240 题 · 按题等权平均 · 分项得分满分 100</p>
        </div>
        <button onClick={onClose} aria-label="关闭">×</button>
      </header>

      {err && <p className="dash__err">读不到结果：{err}</p>}

      {data && (
        <>
          <div className="dash__total">
            <span>{(data.overall * 100).toFixed(1)}</span>
            <small>总体得分</small>
          </div>

          <div className="dash__grid">
            {Object.entries(data.metrics).map(([k, m]) => (
              <section key={k} className="dash__card">
                <h3>{LABEL[k]?.name ?? k}</h3>
                <p className="dash__hint">{LABEL[k]?.hint}</p>
                <div className="dash__bar">
                  <i style={{ width: `${Math.min(1, m.score) * 100}%` }} />
                </div>
                <p className="dash__score">
                  {(m.score * 100).toFixed(1)} <small>/ 100 · {m.n} 题</small>
                </p>
                {m.fails.length > 0 && (
                  <ul className="dash__fails">
                    {m.fails.map((f) => (
                      <li key={f.qid}>
                        <code>{f.qid}</code> {f.reason}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            ))}
          </div>

          <footer className="dash__foot">
            <p>
              模型 <code>{data.model}</code> · 花费 ¥{data.cost_cny} · 全部离线可复算
            </p>
            <p className="dash__caveat">
              事实判定与编排共用课程数据，自检分数可能偏高。问答测的是离线脚本，网页检索另需独立验证。
            </p>
          </footer>
        </>
      )}
    </div>
  );
}
