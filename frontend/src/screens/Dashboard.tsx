import { useEffect, useState } from "react";
import { ChatPanel } from "../components/ChatPanel";
import { EnquiryTimeline } from "../components/EnquiryTimeline";
import { IssueCard } from "../components/IssueCard";
import { PaymentGrid } from "../components/PaymentGrid";
import { UtilisationBars } from "../components/UtilisationBars";
import { niceDate } from "../format";
import { useApp, useAppDispatch } from "../hooks";
import { backToReview, save, startOver } from "../store";
import type { Analysis, CreditReport } from "../types";

/** Counts up to the score once, on load (a plain-CSS/JS take on Magic UI's NumberTicker). */
function useCountUp(target: number | null, ms = 900) {
  const still = target === null || matchMedia("(prefers-reduced-motion: reduce)").matches;
  const [value, setValue] = useState(still ? target : 300);
  useEffect(() => {
    if (still) return setValue(target);
    const from = 300, start = performance.now();
    let frame = 0;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / ms);
      setValue(Math.round(from + (target - from) * (1 - (1 - t) ** 3)));
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [target, ms, still]);
  return value;
}

export function Dashboard() {
  const dispatch = useAppDispatch();
  const report = useApp((s) => s.report) as CreditReport;
  const analysis = useApp((s) => s.analysis) as Analysis;
  const explanationsError = useApp((s) => s.explanationsError);
  const offline = useApp((s) => s.offline);
  const saved = useApp((s) => s.save);
  const score = useCountUp(report.score);

  return (
    <div className="dashboard">
      <header className="band navy">
        <div className="wrap">
          <div className="summary">
            <div className="score">
              <span>Credit score</span>
              <strong className="num" aria-label={`Credit score ${report.score ?? "not shown"}`}>{score ?? "–"}</strong>
            </div>
            <dl>
              <div><dt>Report date</dt><dd>{niceDate(report.report_date)}</dd></div>
              <div><dt>Card utilisation</dt><dd className="num">{analysis.card_utilisation_overall === null ? "No cards" : `${analysis.card_utilisation_overall.toFixed(1)}%`}</dd></div>
              <div><dt>Issues found</dt><dd className="num">{analysis.issues.length}</dd></div>
            </dl>
            <div className="summary-actions">
              {offline && <span className="badge">Offline demo data</span>}
              <button className="secondary" onClick={() => dispatch(save())} disabled={saved !== "idle"}
                title="Stores what we read and found. Never the PDF.">
                {saved === "saving" ? "Saving…" : saved === "saved" ? "Saved ✓" : "Save analysis"}
              </button>
              <button className="secondary" onClick={() => dispatch(startOver())}>New report</button>
            </div>
          </div>
          <PaymentGrid accounts={report.accounts} />
          <p className="edit-hint">
            Got a detail wrong? <button className="link" onClick={() => dispatch(backToReview())}>Edit what we read</button>
          </p>
        </div>
      </header>

      <div className="wrap columns">
        <section className="block col-main" aria-labelledby="issues-h">
          <h2 id="issues-h">Where you're losing points</h2>
          <p className="block-note">
            Fix them in this order. Bureaus don't publish their formula, so these are impact levels, not exact points.
          </p>
          {explanationsError && <p className="notice">AI explanations are missing: {explanationsError}</p>}
          {analysis.issues.length === 0
            ? <p className="empty">No issues found. Keep paying on time and keep card balances low.</p>
            : <ol className="issues">{analysis.issues.map((i) => <IssueCard key={i.id} issue={i} />)}</ol>}
        </section>

        <aside className="col-side">
          <UtilisationBars accounts={report.accounts} analysis={analysis} />
          <EnquiryTimeline enquiries={report.enquiries} reportDate={report.report_date} analysis={analysis} />
          {analysis.strengths.length > 0 && (
            <section className="block">
              <h2>What's working for you</h2>
              <ul className="strengths">
                {analysis.strengths.map((s) => <li key={s.title}><strong>{s.title}</strong><span>{s.evidence}</span></li>)}
              </ul>
            </section>
          )}
        </aside>
      </div>
      <ChatPanel />
    </div>
  );
}
