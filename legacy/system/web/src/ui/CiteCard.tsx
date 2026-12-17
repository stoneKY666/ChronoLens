import type { Claim } from "../score/types";

export function CiteCard({ claim, onClose }: { claim: Claim; onClose: () => void }) {
  return (
    <aside className="citecard" role="dialog" aria-label="出處">
      <button className="citecard__close" onClick={onClose} aria-label="关闭">
        ×
      </button>
      <h3>出處</h3>
      <p className="citecard__claim">{claim.text}</p>
      <ul>
        {claim.cites.map((c, i) => (
          <li key={i}>
            <div className="citecard__src">
              {c.kind === "structured" ? (
                <>
                  <span className="tag">{c.source}</span>
                  <code>{c.table}</code>
                  <span className="citecard__pk">
                    {Object.entries(c.pk)
                      .map(([k, v]) => `${k}=${v}`)
                      .join(" · ")}
                  </span>
                </>
              ) : (
                <>
                  <span className="tag">{c.source}</span>
                  {c.juan && <span className="citecard__juan">{c.juan}</span>}
                </>
              )}
            </div>
            {c.kind === "textual" && (
              <blockquote>{c.quote || c.quote_anchor || "（原文待核）"}</blockquote>
            )}
            {c.kind === "structured" && c.fields && (
              <dl className="citecard__fields">
                {Object.entries(c.fields).map(([k, v]) => (
                  <div key={k}>
                    <dt>{k}</dt>
                    <dd>{String(v)}</dd>
                  </div>
                ))}
              </dl>
            )}
          </li>
        ))}
      </ul>
      <p className="citecard__note">核对时请区分史料原文与讲稿解读。</p>
    </aside>
  );
}
