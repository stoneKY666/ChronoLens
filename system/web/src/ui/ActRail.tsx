import type { Act } from "../score/types";

export function ActRail({ acts, current, onPick }: { acts: Act[]; current: number; onPick: (i: number) => void }) {
  return (
    <nav className="rail" aria-label="幕">
      {acts.map((a, i) => (
        <button
          key={a.id}
          className={"rail__item" + (i === current ? " is-current" : "") + (i < current ? " is-past" : "")}
          onClick={() => onPick(i)}
        >
          <span className="rail__num">{String(i + 1).padStart(2, "0")}</span>
          <span className="rail__title">{a.title}</span>
          <span className="rail__sub">{a.subtitle}</span>
        </button>
      ))}
    </nav>
  );
}
