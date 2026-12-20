import { inr, niceDate } from "../format";
import type { Analysis, Enquiry } from "../types";

const DAY = 86_400_000;
const toTime = (iso: string) => new Date(`${iso}T00:00:00`).getTime();

export function EnquiryTimeline({ enquiries, reportDate, analysis }: { enquiries: Enquiry[]; reportDate: string; analysis: Analysis }) {
  const end = toTime(reportDate);
  const startDate = new Date(end);
  startDate.setMonth(startDate.getMonth() - 6);
  const start = startDate.getTime();
  const recent = enquiries
    .filter((e) => toTime(e.date) >= start && toTime(e.date) <= end)
    .sort((a, b) => a.date.localeCompare(b.date));
  const at = (t: number) => `${((t - start) / (end - start)) * 100}%`;

  return (
    <section className="block">
      <h2>Credit applications</h2>
      <p className="block-note">
        {analysis.enquiries_last_6m} in the last 6 months, {analysis.enquiries_last_30d} of them in the last 30 days.
        Each application leaves an enquiry on your report.
      </p>
      <div className="timeline" aria-hidden>
        <span className="recent-zone" style={{ left: at(end - 30 * DAY), right: 0 }} />
        {recent.map((e, i) => <i key={i} className="dot" style={{ left: at(toTime(e.date)) }} title={`${e.lender}, ${niceDate(e.date)}`} />)}
        <small style={{ left: 0 }}>{niceDate(new Date(start).toISOString().slice(0, 7))}</small>
        <small style={{ right: 0 }}>Report date</small>
      </div>
      <ul className="enquiry-list">
        {[...recent].reverse().map((e, i) => (
          <li key={i}>
            <strong>{e.lender}</strong>
            <span>{e.purpose}, {inr(e.amount)}</span>
            <span className="num">{niceDate(e.date)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
