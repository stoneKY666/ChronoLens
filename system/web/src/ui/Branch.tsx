import type { Act } from "../score/types";

export function Branch({
  act,
  onPick,
}: {
  act: Act;
  onPick: (id: string) => void;
}) {
  const branch = act.branch;
  if (!branch) return null;
  return (
    <div className="branch" role="dialog" aria-modal="true" aria-label="选择视角">
      <div className="branch__veil" />
      <div className="branch__inner">
        <p className="branch__eyebrow">第五幕 · 临安</p>
        <h2>{branch.prompt}</h2>
        <div className="branch__options">
          {branch.options.map((o) => (
            <button key={o.id} onClick={() => onPick(o.id)}>
              <strong>{o.label}</strong>
              <span>{(o as { hint?: string }).hint ?? ""}</span>
            </button>
          ))}
        </div>
        <p className="branch__note">事实不变，只是你站的位置不同。</p>
      </div>
    </div>
  );
}
