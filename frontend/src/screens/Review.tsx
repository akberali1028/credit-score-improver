import { useApp, useAppDispatch } from "../hooks";
import { editField, runAnalysis, showResults, startOver } from "../store";
import { accountName, niceDate } from "../format";
import type { CreditReport } from "../types";

type FieldProps = {
  label: string;
  path: string;
  value: string | number | null;
  type?: "text" | "number";
  flagged: Set<string>;
  nullable?: boolean; // empty means "not in the report" (null), not 0
};

function Field({ label, path, value, type = "text", flagged, nullable }: FieldProps) {
  const dispatch = useAppDispatch();
  const onChange = (raw: string) => {
    const parsed = type === "number" ? (raw === "" ? (nullable ? null : 0) : Math.max(0, Math.round(Number(raw)) || 0)) : raw;
    dispatch(editField({ path, value: parsed }));
  };
  return (
    <label className={`field${flagged.has(path) ? " flagged" : ""}`}>
      <span>{label}</span>
      <input
        type={type} inputMode={type === "number" ? "numeric" : undefined} min={type === "number" ? 0 : undefined}
        value={value ?? ""} onChange={(e) => onChange(e.target.value)} aria-invalid={flagged.has(path)}
      />
    </label>
  );
}

export function Review() {
  const dispatch = useAppDispatch();
  const report = useApp((s) => s.report) as CreditReport;
  const problems = useApp((s) => s.problems);
  const busy = useApp((s) => s.busy === "analyze");
  const offline = useApp((s) => s.offline);
  const hasResults = useApp((s) => s.analysis !== null);
  const flagged = new Set(problems.map((p) => p.field).filter((f): f is string => !!f));

  return (
    <section className="review wrap">
      <header className="screen-head">
        <div>
          <h1>Check what we read</h1>
          <p className="lede">The AI read these details from your report. Fix anything that's wrong before we analyse it.</p>
        </div>
        {offline && <span className="badge">Offline demo data</span>}
      </header>

      {problems.length > 0 && (
        <div className="problems" role="alert">
          <strong>{problems.length === 1 ? "One thing looks off" : `${problems.length} things look off`}</strong>
          <ul>{problems.map((p, i) => <li key={i}>{p.message}</li>)}</ul>
        </div>
      )}

      <div className="review-block">
        <h2>Report</h2>
        <div className="field-row">
          <Field label="Credit score" path="score" value={report.score} type="number" flagged={flagged} nullable />
          <Field label="Report date (YYYY-MM-DD)" path="report_date" value={report.report_date} flagged={flagged} />
        </div>
      </div>

      {report.accounts.map((acc, i) => (
        <div className="review-block" key={i}>
          <h2>{accountName(acc.lender, acc.account_type)}</h2>
          <div className="field-row">
            <Field label="Lender" path={`accounts.${i}.lender`} value={acc.lender} flagged={flagged} />
            <Field label="Account type" path={`accounts.${i}.account_type`} value={acc.account_type} flagged={flagged} />
            <Field label="Account number" path={`accounts.${i}.account_number_masked`} value={acc.account_number_masked} flagged={flagged} />
            <Field label="Opened (YYYY-MM-DD)" path={`accounts.${i}.date_opened`} value={acc.date_opened} flagged={flagged} />
            <Field label="Limit / sanctioned (₹)" path={`accounts.${i}.limit_or_sanctioned`} value={acc.limit_or_sanctioned} type="number" flagged={flagged} />
            <Field label="Current balance (₹)" path={`accounts.${i}.current_balance`} value={acc.current_balance} type="number" flagged={flagged} />
            <Field label="Overdue (₹)" path={`accounts.${i}.amount_overdue`} value={acc.amount_overdue} type="number" flagged={flagged} />
          </div>
          <p className="hint">Payment codes, newest first: 000 on time, 030 / 060 / 090 days late, XXX not reported</p>
          <div className="code-row">
            {acc.payment_history.map((m, j) => (
              <label key={j} className={`code-cell${flagged.has(`accounts.${i}.payment_history.${j}.code`) || flagged.has(`accounts.${i}.payment_history.${j}.month`) ? " flagged" : ""}`}>
                <span>{niceDate(m.month)}</span>
                <input
                  value={m.code} maxLength={3} aria-label={`${acc.lender} ${niceDate(m.month)} payment code`}
                  onChange={(e) => dispatch(editField({ path: `accounts.${i}.payment_history.${j}.code`, value: e.target.value.toUpperCase() }))}
                />
              </label>
            ))}
          </div>
        </div>
      ))}

      <div className="review-block">
        <h2>Credit applications (enquiries)</h2>
        {report.enquiries.length === 0 && <p className="hint">None found.</p>}
        {report.enquiries.map((e, i) => (
          <div className="field-row enquiry" key={i}>
            <Field label="Lender" path={`enquiries.${i}.lender`} value={e.lender} flagged={flagged} />
            <Field label="Date (YYYY-MM-DD)" path={`enquiries.${i}.date`} value={e.date} flagged={flagged} />
            <Field label="Purpose" path={`enquiries.${i}.purpose`} value={e.purpose} flagged={flagged} />
            <Field label="Amount (₹)" path={`enquiries.${i}.amount`} value={e.amount} type="number" flagged={flagged} />
          </div>
        ))}
      </div>

      <div className="sticky-actions">
        {hasResults
          ? <button className="secondary" onClick={() => dispatch(showResults())}>Back to results</button>
          : <button className="secondary" onClick={() => dispatch(startOver())}>Start over</button>}
        <button className="primary" disabled={busy} onClick={() => dispatch(runAnalysis(report))}>
          {busy ? "Analysing…" : "Looks right, analyse"}
        </button>
      </div>
    </section>
  );
}
