import { useEffect, useState } from "react";
import type { Act } from "../score/types";

export function ActTitle({ act, index }: { act: Act; index: number }) {
  const [show, setShow] = useState(true);
  useEffect(() => {
    setShow(true);
    const t = window.setTimeout(() => setShow(false), 3200);
    return () => window.clearTimeout(t);
  }, [act.id]);

  return (
    <div className={"acttitle" + (show ? " is-on" : "")} key={act.id}>
      <span className="acttitle__num">{String(index + 1).padStart(2, "0")}</span>
      <h2>{act.title}</h2>
      <p>{act.subtitle}</p>
      <span className="acttitle__years">
        {act.years[0]}
        {act.years[0] !== act.years[1] ? ` — ${act.years[1]}` : ""}
      </span>
    </div>
  );
}
